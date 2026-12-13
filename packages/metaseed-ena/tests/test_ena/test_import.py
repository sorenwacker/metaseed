"""End-to-end: import_accession wires the client and mapper together."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from metaseed.ena import import_accession
from metaseed.ena.client import EnaClient

if TYPE_CHECKING:
    from collections.abc import Callable

FIXTURE = Path(__file__).parent / "fixtures" / "read_run.json"


def _handler() -> Callable[[httpx.Request], httpx.Response]:
    payload = json.loads(FIXTURE.read_text())
    return lambda _r: httpx.Response(200, json=payload)


def _mock_client() -> EnaClient:
    transport = httpx.MockTransport(_handler())
    return EnaClient(http_client=httpx.Client(transport=transport))


def test_import_accession_builds_an_ena_dataset():
    client = import_accession("PRJEB10000", client=_mock_client())

    assert client.profile == "ena"
    types = {e["_type"] for e in client.serialize()["entities"]}
    assert {"Study", "Sample", "Experiment", "Run", "File"} <= types


def test_the_import_makes_every_request_through_the_caller_s_http_client():
    """A host's address guard lives in the client it passes (#495).

    Outside connections are blocked in this test, so a request made around
    the given client fails the import.
    """
    seen: list[httpx.Request] = []
    answer = _handler()

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    http_client = httpx.Client(transport=httpx.MockTransport(record))

    client = import_accession("PRJEB10000", http_client=http_client)

    assert seen
    assert {"Study", "Sample", "Experiment", "Run", "File"} <= {
        e["_type"] for e in client.serialize()["entities"]
    }
