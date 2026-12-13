"""End-to-end: import_brapi wires the client and mapper together."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import httpx

from metaseed.brapi import import_brapi
from metaseed.brapi.client import BrapiClient

if TYPE_CHECKING:
    from collections.abc import Callable

FIXTURE = Path(__file__).parent / "fixtures" / "brapi.json"
BASE_URL = "https://test-server.brapi.org/brapi/v2"


def _handler() -> Callable[[httpx.Request], httpx.Response]:
    payloads = json.loads(FIXTURE.read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        key = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json=payloads[key])

    return handler


def _mock_client() -> BrapiClient:
    transport = httpx.MockTransport(_handler())
    return BrapiClient(BASE_URL, http_client=httpx.Client(transport=transport))


def test_import_brapi_builds_a_miappe_dataset():
    client = import_brapi(BASE_URL, client=_mock_client())

    assert client.profile == "miappe"
    types = {e["_type"] for e in client.serialize()["entities"]}
    assert {
        "Investigation",
        "Study",
        "BiologicalMaterial",
        "ObservationUnit",
        "ObservedVariable",
        "DataFile",
    } <= types


def test_import_brapi_filters_to_one_study():
    client = import_brapi(BASE_URL, study_db_id="1001", client=_mock_client())

    studies = [e for e in client.serialize()["entities"] if e["_type"] == "Study"]
    assert {s["unique_id"] for s in studies} == {"1001"}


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

    client = import_brapi(BASE_URL, http_client=http_client)

    assert seen
    assert {"Investigation", "Study", "ObservationUnit"} <= {
        e["_type"] for e in client.serialize()["entities"]
    }
