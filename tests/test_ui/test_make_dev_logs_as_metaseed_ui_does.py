"""`make dev` starts the web interface as `metaseed ui --reload` (no issue; found with #910).

`make dev` ran uvicorn on the application, past the logging set-up of
`metaseed ui`, so a developer's server logged through the handler the MCP SDK
installs, which renders each traceback with highlighted source: the slow
Validate of #910 on the browser tests' servers, whose start was fixed then. A
reloading server serves the application from a process of its own, so the
application it builds sets up metaseed's logging itself.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import pytest

import metaseed
from metaseed.logging import OneLineFormatter
from metaseed.ui import app as ui_app

REPO = Path(__file__).resolve().parents[2]


def _recipe(target: str) -> str:
    """The commands of one Makefile target."""
    text = (REPO / "Makefile").read_text()
    match = re.search(rf"^{target}:.*\n((?:\t.*\n?)+)", text, re.MULTILINE)
    assert match, f"the Makefile has no {target} target"
    return match.group(1)


def test_make_dev_starts_metaseed_ui_with_reload() -> None:
    recipe = _recipe("dev")

    assert "metaseed ui" in recipe and "--reload" in recipe, recipe
    assert "uvicorn" not in recipe, recipe


def test_the_reloading_server_s_app_logs_through_metaseed() -> None:
    logger = logging.getLogger("metaseed")
    saved = (logger.handlers[:], logger.propagate, logger.level)
    logger.handlers.clear()
    logger.propagate = True
    try:
        ui_app.logged_app()

        assert logger.propagate is False
        assert any(isinstance(h.formatter, OneLineFormatter) for h in logger.handlers)
    finally:
        logger.handlers[:], logger.propagate = saved[0], saved[1]
        logger.setLevel(saved[2])


def test_reload_watches_the_package_and_serves_the_logged_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: dict[str, Any] = {}

    def run(target: Any, **kwargs: Any) -> None:
        called.update(kwargs, target=target)

    monkeypatch.setattr("uvicorn.run", run)

    ui_app.run_ui(port=8765, reload=True)

    assert called["target"] == "metaseed.ui.app:logged_app"
    assert called["factory"] is True
    assert called["reload_dirs"] == [str(Path(metaseed.__file__).resolve().parent)]
