"""Tests for the ENA Portal client.

The request shape and JSON parsing are checked hermetically with a mock
transport. A live smoke test against the real ENA API is marked ``network`` and
skipped by the default test run.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from metaseed.ena.client import EnaClient

FIXTURE = Path(__file__).parent / "fixtures" / "read_run.json"


def test_read_run_builds_the_request_and_parses_rows():
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["user_agent"] = request.headers.get("user-agent", "")
        return httpx.Response(200, json=json.loads(FIXTURE.read_text()))

    client = EnaClient(http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    rows = client.read_run("PRJEB10000")

    assert len(rows) == 2
    assert "result=read_run" in captured["url"]
    assert "accession=PRJEB10000" in captured["url"]
    assert "fields=all" in captured["url"]  # every column ENA publishes
    assert "metaseed" in captured["user_agent"]  # EBI etiquette


def test_read_run_returns_empty_list_for_non_list_payload():
    client = EnaClient(
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={}))
        )
    )
    assert client.read_run("PRJEB000") == []


def test_read_run_raises_on_http_error():
    client = EnaClient(
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(500))
        )
    )
    with pytest.raises(httpx.HTTPStatusError):
        client.read_run("PRJEB10000")


@pytest.mark.network
def test_read_run_live_smoke():
    """Hit the real ENA Portal API (opt-in: ``-m network``)."""
    rows = EnaClient().read_run("ERR164407")
    assert isinstance(rows, list)
    if rows:
        assert "run_accession" in rows[0]


@pytest.mark.network
def test_a_public_run_imports_into_a_valid_dataset():
    """An accession goes through the import action end to end (#644).

    The run, its experiment, sample and study arrive linked as ENA serves
    them, and the result passes the ena profile.
    """
    from metaseed.ena import import_accession

    client = import_accession("ERR164407")
    by_type: dict[str, list[dict]] = {}
    for entity in client.serialize()["entities"]:
        by_type.setdefault(entity["_type"], []).append(entity)
    (run,) = by_type["Run"]
    (experiment,) = by_type["Experiment"]
    (sample,) = by_type["Sample"]

    assert run["accession"] == "ERR164407"
    assert run["experiment_ref"] == experiment["accession"]
    assert experiment["sample_ref"] == sample["accession"]
    assert sample["study_ref"] == by_type["Study"][0]["accession"]
    assert not client.validate().issues


def test_the_client_waits_as_long_as_ena_takes_to_answer(monkeypatch):
    """On 261211 ENA took 44 s to answer read_run for PRJEB1234 (916 runs) and
    up to 30 s for its analyses. A 30 s read timeout failed the import on every
    retry (#563), so the default must leave room for answers that slow."""
    seen = {}

    def fake_request_json(url, **kwargs):
        seen["timeout"] = kwargs["timeout"]
        return []

    # Patch the namespace EnaClient calls into: other tests re-import
    # metaseed.ena, after which the module under that name is a new copy.
    monkeypatch.setitem(EnaClient._rows.__globals__, "request_json", fake_request_json)
    EnaClient().read_run("PRJEB1234")
    assert seen["timeout"] >= 120
