"""The term sources live as long as the application, not one request (#697).

``get_term_source()`` kept its router in a context variable. A web request runs
in a copy of the server's context, so what one request stored the next never
saw: every typeahead built a new router and a new OLS client, and the cache
and rate limit OLS's fair-use terms call for never applied.
"""

from __future__ import annotations

import ast
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from metaseed.services import ontology as ontology_module
from metaseed.services.terms import TermRouter
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def searches(monkeypatch) -> list[str]:
    """Answer OLS searches with no hits, recording each one asked."""
    asked: list[str] = []

    def _answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search"):
            asked.append(str(request.url))
        return httpx.Response(200, json={"response": {"docs": []}})

    real_client = httpx.Client

    def _client(*args, **kwargs) -> httpx.Client:
        return real_client(*args, transport=httpx.MockTransport(_answer), **kwargs)

    monkeypatch.setenv("METASEED_OLS_BASE_URL", "https://ols.example.org/api")
    monkeypatch.delenv("METASEED_VOCABULARIES", raising=False)
    monkeypatch.setattr(ontology_module.httpx, "Client", _client)
    return asked


def test_a_repeated_search_asks_ols_once(searches: list[str]) -> None:
    client = TestClient(create_app(AppState()))

    for _ in range(2):
        response = client.get("/api/ontology/search", params={"q": "test-leaf"})
        assert response.status_code == 200, response.text

    assert len(searches) == 1, searches


def test_the_app_answers_from_the_sources_it_was_composed_with() -> None:
    router = TermRouter(sources=[])
    app = create_app(AppState(), term_source=router)

    assert app.state.term_source is router


#: The modules that may build the configured term sources: the places an
#: application is composed, and the library entry points a person calls
#: without composing anything.
_COMPOSERS = {
    "src/metaseed/services/terms.py",  # defines it
    "src/metaseed/ui/app.py",
    "src/metaseed/agent/mcp/context.py",
    "src/metaseed/cli/commands/ontology.py",
    "packages/metaseed-seek/src/metaseed/seek/cli.py",  # seek provision (#805)
    "src/metaseed/validators/dataset.py",
    "src/metaseed/api/validation.py",  # MetaseedClient.validate()
    "src/metaseed/validators/cv.py",
    "src/metaseed/facade/entity_type.py",  # validate_ontology_term(s)
}


def _callers_of_get_term_source() -> set[str]:
    files = list((ROOT / "src" / "metaseed").rglob("*.py")) + list(
        (ROOT / "packages").glob("*/src/**/*.py")
    )
    return {
        str(path.relative_to(ROOT))
        for path in files
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and ast.unparse(node.func).split(".")[-1] == "get_term_source"
    }


def test_only_a_composer_asks_for_the_configured_sources() -> None:
    assert _callers_of_get_term_source() <= _COMPOSERS
