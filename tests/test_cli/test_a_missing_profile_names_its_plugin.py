"""A command names the plugin a missing profile comes from (#664).

The library's ``ProfileNotFoundError`` and the loader end a missing profile's
message with the extra that installs it; the command line's own check said only
``Unknown profile``.
"""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from metaseed.cli.app import app
from metaseed.profiles import ProfileFactory


def test_a_profile_whose_plugin_is_missing_names_the_extra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # As without the plugin installed: no profile of that name is listed.
    monkeypatch.setattr(ProfileFactory, "list_profiles", lambda _self: ["miappe"])

    result = CliRunner().invoke(
        app, ["profile", "schema", "--profile", "pride", "--version", "1.0"]
    )

    assert result.exit_code == 3
    assert "Install metaseed[pride] to use it." in result.output


def test_the_hint_has_one_implementation() -> None:
    import ast
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "metaseed"
    callers = sorted(
        str(path.relative_to(src))
        for path in src.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "install_hint"
    )
    assert callers == ["specs/loader.py"]
