"""Browser tests start the web interface on a data directory of their own (#661).

The server runs as a subprocess. Its fixture is module-scoped, so pytest set it
up before the function-scoped fixture that redirects the data directory, and
the server read and wrote the developer's real datasets, specifications and
settings. A server whose output went to an unread pipe blocked once the pipe
filled, and the run never ended (#658).
"""

from __future__ import annotations

import socket
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.test_ui import ui_server as module
from tests.test_ui.ui_server import free_port, ui_server

REPO = Path(__file__).resolve().parents[2]
THIS = Path(__file__).resolve()
HELPER = Path(module.__file__).resolve()


class _FakeServer:
    """A server process that is up at once and, if asked, ignores a terminate."""

    def __init__(self, *, stubborn: bool = False) -> None:
        self.stubborn = stubborn
        self.killed = False

    def poll(self) -> int | None:
        return -9 if self.killed else None

    def terminate(self) -> None:
        pass

    def wait(self, timeout: float | None = None) -> int:
        if self.stubborn and not self.killed:
            raise subprocess.TimeoutExpired("uvicorn", timeout or 0)
        return 0

    def kill(self) -> None:
        self.killed = True


def _launch(
    monkeypatch: pytest.MonkeyPatch, server: _FakeServer, data_dir: Path
) -> dict[str, Any]:
    """Run ``ui_server`` against a fake process; return what it was started with."""
    seen: dict[str, Any] = {}
    port = free_port()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    def popen(args: list[str], **kwargs: Any) -> _FakeServer:
        # The port answers once the "server" starts, as uvicorn's would.
        seen.update(kwargs, args=args)
        listener.bind(("127.0.0.1", port))
        listener.listen()
        return server

    monkeypatch.setattr(module.subprocess, "Popen", popen)
    try:
        with ui_server(port, data_dir):
            pass
    finally:
        listener.close()
    return seen


@pytest.fixture
def real_data_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand-in for the developer's own data directory, set in the environment."""
    home = tmp_path / "real-data-home"
    monkeypatch.setenv("XDG_DATA_HOME", str(home))
    monkeypatch.setenv("METASEED_DATASETS_DIR", str(home / "metaseed" / "datasets"))
    return home


def test_the_server_reads_and_writes_only_its_own_data_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_data_home: Path
) -> None:
    data_dir = tmp_path / "server-data"

    env = _launch(monkeypatch, _FakeServer(), data_dir)["env"]

    assert env["XDG_DATA_HOME"] == str(data_dir)
    assert env["METASEED_DATASETS_DIR"] == str(data_dir / "datasets")


def test_the_server_output_goes_to_a_log_file_not_a_pipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "server-data"

    stdout = _launch(monkeypatch, _FakeServer(), data_dir)["stdout"]

    assert stdout is not subprocess.PIPE
    assert Path(stdout.name) == data_dir / "server.log"


def test_a_server_that_does_not_stop_is_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _FakeServer(stubborn=True)

    _launch(monkeypatch, server, tmp_path / "server-data")

    assert server.killed


def test_the_server_logs_as_metaseed_ui_does(tmp_path: Path) -> None:
    """The servers ran uvicorn on the app, past metaseed's logging set-up, so the
    MCP SDK's root handler took their records and rendered each traceback with
    highlighted source: Validate during an outage took 55 seconds (#910)."""
    data_dir = tmp_path / "server-data"

    with ui_server(free_port(), data_dir):
        log = (data_dir / "server.log").read_text()

    assert "INFO     metaseed.ui.app: Starting Metaseed UI at" in log


def _test_files() -> list[Path]:
    roots = [REPO / "tests", *sorted((REPO / "packages").glob("*/tests"))]
    return [p for root in roots for p in sorted(root.rglob("*.py"))]


def _starts_the_interface(path: Path) -> bool:
    text = path.read_text()
    return "metaseed.ui.app:app" in text or ("metaseed ui" in text and "Popen" in text)


def test_no_test_starts_the_interface_outside_the_helper() -> None:
    offenders = [
        str(p.relative_to(REPO))
        for p in _test_files()
        if p not in (THIS, HELPER) and _starts_the_interface(p)
    ]
    assert not offenders, (
        f"start the web interface through tests/test_ui/ui_server.py: {offenders}"
    )


def test_the_scan_sees_a_server_started_by_hand(tmp_path: Path) -> None:
    planted = tmp_path / "test_planted.py"
    planted.write_text(
        'subprocess.Popen(["uv", "run", "uvicorn", "metaseed.ui.app:app"])\n'
    )
    assert _starts_the_interface(planted)


def test_the_server_does_not_ask_the_public_ontology_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A browser test's term lookups fail at once instead of waiting on OLS4 (#773).

    With the public service, Validate on an example with ontology terms waited
    30 seconds per slow request and outlasted the browser's script timeout.
    """
    monkeypatch.delenv("METASEED_OLS_BASE_URL", raising=False)

    url = module.server_env(tmp_path)["METASEED_OLS_BASE_URL"]
    host, _, port = url.removeprefix("http://").partition("/")[0].partition(":")

    assert host == "127.0.0.1"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        assert probe.connect_ex((host, int(port))) != 0


def test_a_test_may_point_the_server_at_a_source_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("METASEED_OLS_BASE_URL", "http://127.0.0.1:9/ols4/api")

    assert (
        module.server_env(tmp_path)["METASEED_OLS_BASE_URL"]
        == "http://127.0.0.1:9/ols4/api"
    )
