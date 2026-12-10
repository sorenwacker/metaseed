"""A metaseed web interface server for the browser tests, on a port of its own.

The tests used fixed ports and judged the server ready once something answered
on the port, so a port another application held made them run against that
application (#552).
"""

from __future__ import annotations

import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def free_port() -> int:
    """A port no process on this machine is listening on right now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def ui_server(port: int, env: dict[str, str]) -> Iterator[subprocess.Popen[bytes]]:
    """Run the web interface on ``port`` until the block ends.

    Raises:
        RuntimeError: If the port is taken, or the server exits or does not
            answer within 15 seconds; with its output.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(f"Port {port} is already in use by another process")
    proc = subprocess.Popen(
        ["uv", "run", "uvicorn", "metaseed.ui.app:app", "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=REPO_ROOT,
        env=env,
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
        if proc.poll() is not None or _ == 29:
            proc.terminate()
            output = proc.stdout.read().decode() if proc.stdout else ""
            raise RuntimeError(f"Server on port {port} did not start: {output}")
        time.sleep(0.5)
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
