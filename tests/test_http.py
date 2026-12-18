"""Tests for the shared HTTP retry helper (metaseed.http_retry)."""

from __future__ import annotations

import ast
from pathlib import Path

import httpx
import pytest

from metaseed.http_retry import request_json


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_retries_a_503_then_succeeds():
    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    result = request_json(
        "https://x/", http_client=_client(handler), retries=3, backoff=0.0
    )
    assert result == {"ok": True}
    assert calls["n"] == 3  # two retries, then success


def test_retries_a_connection_timeout():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectTimeout("boom", request=request)
        return httpx.Response(200, json=[])

    assert (
        request_json("https://x/", http_client=_client(handler), retries=2, backoff=0.0)
        == []
    )
    assert calls["n"] == 2


def test_raises_after_exhausting_retries():
    client = _client(lambda _r: httpx.Response(503))
    with pytest.raises(httpx.HTTPStatusError):
        request_json("https://x/", http_client=client, retries=2, backoff=0.0)


def test_does_not_retry_a_404():
    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(404)

    with pytest.raises(httpx.HTTPStatusError):
        request_json("https://x/", http_client=_client(handler), retries=3, backoff=0.0)
    assert calls["n"] == 1  # 404 is not retryable


def test_a_retry_in_a_unit_test_does_not_wait():
    """The root conftest makes the backoff return at once for unit tests.

    Each importer's mocked-500 test waited out the real backoff -- 3.5 s for
    ENA and PRIDE, 6 s for BrAPI -- for nothing a test can observe. The retries
    still happen; only the pause is skipped (docs/development/testing.md).
    """
    import time

    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503)

    started = time.monotonic()
    with pytest.raises(httpx.HTTPStatusError):
        request_json(
            "https://x/", http_client=_client(handler), retries=2, backoff=60.0
        )

    assert calls["n"] == 3
    assert time.monotonic() - started < 5


# The clients that fetch records for an import. SEEK writes as well as reads
# and has its own request method; it is not an importer client.
IMPORTER_CLIENTS = sorted(
    path
    for path in (Path(__file__).parents[1] / "packages").glob(
        "metaseed-*/src/metaseed/*/client.py"
    )
    if path.parent.name != "seek"
)
HTTP_METHODS = {"get", "post", "head", "request", "stream", "send"}


def _direct_requests(path: Path) -> list[str]:
    """``httpx.<method>(...)`` and ``<...client>.<method>(...)`` calls in ``path``."""
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in HTTP_METHODS
        ):
            continue
        owner = node.func.value
        name = owner.id if isinstance(owner, ast.Name) else ""
        name = owner.attr if isinstance(owner, ast.Attribute) else name
        if name == "httpx" or "client" in name.lower():
            found.append(f"{path.name}:{node.lineno} {name}.{node.func.attr}")
    return found


def test_the_importer_clients_are_found() -> None:
    assert {p.parent.name for p in IMPORTER_CLIENTS} >= {
        "brapi",
        "ena",
        "metabolights",
        "pride",
    }


@pytest.mark.parametrize("path", IMPORTER_CLIENTS, ids=lambda p: p.parent.name)
def test_an_importer_client_requests_only_through_the_retrying_helper(
    path: Path,
) -> None:
    """A request made around ``metaseed.http_retry`` is not retried: the
    MetaboLights client fetched its ISA-Tab files that way, and one dropped
    connection discarded every table of the study (#808)."""
    assert _direct_requests(path) == []
