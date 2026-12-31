"""A metaseed web interface server for the browser tests.

Each server gets a port of its own (#552): with fixed ports the tests ran
against whatever application held the port. Each also gets a data directory of
its own (#661): the server is a subprocess started by a module-scoped fixture,
before the function-scoped fixture that redirects the data directory, so it
read and wrote the developer's real datasets, specifications and settings.
"""

from __future__ import annotations

import os
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

#: Seconds a server gets to stop after a terminate before it is killed.
STOP_TIMEOUT = 10


def free_port() -> int:
    """A port no process on this machine is listening on right now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def server_env(data_dir: Path) -> dict[str, str]:
    """The calling environment with every metaseed data location in ``data_dir``.

    Set here rather than inherited, so the server's data does not depend on
    which fixtures ran before it. OLS is a local port nothing listens on unless
    the test names a source itself: every lookup fails at once and is reported
    as not checked, instead of waiting on the public service (#773).
    """
    return {
        **os.environ,
        "XDG_DATA_HOME": str(data_dir),
        "METASEED_DATASETS_DIR": str(data_dir / "datasets"),
        "METASEED_OLS_BASE_URL": os.environ.get("METASEED_OLS_BASE_URL")
        or f"http://127.0.0.1:{free_port()}/ols4/api",
    }


def _stop(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


@contextmanager
def ui_server(port: int, data_dir: Path) -> Iterator[subprocess.Popen[bytes]]:
    """Run the web interface on ``port``, on ``data_dir``, until the block ends.

    The server's output goes to ``data_dir/server.log``. A pipe nobody reads
    fills up, and the server then blocks on its next log line and again at
    shutdown, so the run never ended (#658).

    Args:
        port: The port to serve on; it must be free.
        data_dir: The server's data directory, used for its datasets,
            specifications and settings. Created if missing.

    Raises:
        RuntimeError: If the port is taken, or the server exits or does not
            answer within 15 seconds; with its log.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(f"Port {port} is already in use by another process")
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / "server.log"
    with log_path.open("wb") as log:
        proc = subprocess.Popen(
            # The command researchers run, so the server logs through metaseed's
            # handler; uvicorn on the app left it to the MCP SDK's (#910).
            ["uv", "run", "metaseed", "ui", "--port", str(port)],
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=REPO_ROOT,
            env=server_env(data_dir),
        )
        try:
            for _ in range(30):
                if proc.poll() is not None:
                    break
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                    sock.settimeout(1)
                    if sock.connect_ex(("127.0.0.1", port)) == 0:
                        break
                time.sleep(0.5)
            else:
                _stop(proc)
                raise RuntimeError(
                    f"Server on port {port} did not answer: {log_path.read_text()}"
                )
            if proc.poll() is not None:
                raise RuntimeError(
                    f"Server on port {port} exited: {log_path.read_text()}"
                )
            time.sleep(0.5)
            yield proc
        finally:
            _stop(proc)
