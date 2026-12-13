"""End-to-end: import_accession wires the client and mapper together."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from metaseed.pride import import_accession
from metaseed.pride.client import PrideClient

if TYPE_CHECKING:
    from collections.abc import Callable

FIXTURES = Path(__file__).parent / "fixtures"


def _handler() -> Callable[[httpx.Request], httpx.Response]:
    project = json.loads((FIXTURES / "project.json").read_text())
    files = json.loads((FIXTURES / "files.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/files"):
            return httpx.Response(200, json=files)
        return httpx.Response(200, json=project)

    return handler


def _mock_client() -> PrideClient:
    transport = httpx.MockTransport(_handler())
    return PrideClient(http_client=httpx.Client(transport=transport))


def test_import_accession_builds_a_pride_dataset():
    client = import_accession("PXD000001", client=_mock_client())

    assert client.profile == "pride"
    entities = client.serialize()["entities"]
    # A tree, not a single node: every record the API returns is its own
    # entity, so a user can open and edit them one at a time.
    assert {e["_type"] for e in entities} == {
        "Dataset",
        "Species",
        "Instrument",
        "Modification",
        "Contact",
        "Publication",
        "Sample",
        "DataFile",
    }

    dataset = entities[0]
    assert dataset["accession"] == "PXD000001"

    by_type: dict[str, list[dict]] = {}
    for entity in entities:
        by_type.setdefault(entity["_type"], []).append(entity)
    assert len(by_type["DataFile"]) == 3
    assert len(by_type["Contact"]) == 2
    assert by_type["Species"][0]["name"] == "Erwinia carotovora"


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

    client = import_accession("PXD000001", http_client=http_client)

    assert seen
    assert {"Dataset", "Contact"} <= {
        e["_type"] for e in client.serialize()["entities"]
    }
