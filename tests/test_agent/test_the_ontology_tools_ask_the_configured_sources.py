"""The MCP ontology tools answer from the configured sources alone (#700).

`get_ontology_term` and `list_ontologies` kept an OLS client of their own: a
hard-coded EBI address, no cache, no rate limiter and its own error rules. A
term the router had already fetched was asked a second time, a rate-limited
OLS (HTTP 429) was reported as "Term not found", and `METASEED_OLS_BASE_URL`
did not reach the ontology list.
"""

from __future__ import annotations

import json
from urllib.parse import quote

import httpx
import pytest

from metaseed.agent.mcp.context import clear_context
from metaseed.agent.mcp.server import create_server
from metaseed.services import ontology as ontology_module

from .helpers import get_tool

BASE = "https://ols.example.org/api"
TEMPERATURE = "http://purl.obolibrary.org/obo/PATO_0000146"
LIMITED = "http://purl.obolibrary.org/obo/PATO_0000429"


def _term_path(iri: str) -> str:
    return f"/api/ontologies/pato/terms/{quote(quote(iri, safe=''), safe='')}"


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    """Stand in for OLS at ``BASE``, recording the path of every request."""
    paths: list[str] = []

    def _answer(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode().split("?")[0]
        paths.append(path)
        if path == _term_path(TEMPERATURE):
            return httpx.Response(
                200,
                json={
                    "obo_id": "PATO:0000146",
                    "label": "temperature",
                    "ontology_prefix": "PATO",
                    "iri": TEMPERATURE,
                    "description": ["A physical quality of the thermal energy."],
                    "synonyms": ["thermal quality"],
                    "is_obsolete": False,
                    "annotation": {"has_obo_namespace": ["quality"]},
                },
            )
        if path == _term_path(LIMITED):
            return httpx.Response(429, text="Too Many Requests")
        if path == "/api/ontologies":
            return httpx.Response(
                200,
                json={
                    "_embedded": {
                        "ontologies": [
                            {
                                "ontologyId": "pato",
                                "config": {
                                    "title": "Phenotype And Trait Ontology",
                                    "preferredPrefix": "PATO",
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404)

    real_client = httpx.Client

    def _client(*args, **kwargs) -> httpx.Client:
        return real_client(*args, transport=httpx.MockTransport(_answer), **kwargs)

    monkeypatch.setenv("METASEED_OLS_BASE_URL", BASE)
    monkeypatch.delenv("METASEED_VOCABULARIES", raising=False)
    monkeypatch.setattr(ontology_module.httpx, "Client", _client)
    clear_context()
    yield paths
    clear_context()


def test_a_term_is_asked_of_ols_once(asked: list[str]) -> None:
    tool = get_tool(create_server(), "get_ontology_term")

    answer = json.loads(tool(term_id="PATO:0000146"))

    assert (answer["label"], answer["definition"], answer["is_obsolete"]) == (
        "temperature",
        "A physical quality of the thermal energy.",
        False,
    )
    assert answer["namespace"] == ["quality"]
    assert asked.count(_term_path(TEMPERATURE)) == 1, asked


def test_a_rate_limited_ols_is_not_checked_rather_than_absent(
    asked: list[str],
) -> None:
    tool = get_tool(create_server(), "get_ontology_term")

    answer = json.loads(tool(term_id="PATO:0000429"))

    assert answer.get("checked") is False, answer
    assert "not found" not in json.dumps(answer).lower()


def test_the_ontology_list_comes_from_the_configured_service(
    asked: list[str],
) -> None:
    tool = get_tool(create_server(), "list_ontologies")

    answer = json.loads(tool(rows=10))

    assert [o["id"] for o in answer["ontologies"]] == ["pato"], answer
    assert answer["ontologies"][0]["prefix"] == "PATO"
