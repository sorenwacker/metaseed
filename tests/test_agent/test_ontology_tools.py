"""Tests for the ontology lookup MCP tools.

Every tool asks whichever term sources are configured, so they are tested
against the port: a fake source stands in for OLS, and the adapter's own
reading of OLS answers is tested in tests/test_services.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import ClassVar

import pytest

from metaseed.agent.mcp.context import resolve_default_context
from metaseed.agent.mcp.server import create_server
from metaseed.services.local_terms import LocalTerm, LocalVocabulary
from metaseed.services.ontology import OntologyTerm
from metaseed.services.terms import TermRouter

from .helpers import get_tool


@contextmanager
def _answering(*sources: object) -> Iterator[None]:
    """Have the session the tools serve ask ``sources``, then restore its own."""
    context = resolve_default_context()
    previous = context.term_source
    context.term_source = TermRouter(list(sources))
    try:
        yield
    finally:
        context.term_source = previous


class _FakeSource:
    """A term source holding two PATO terms, or failing outright."""

    TERMS: ClassVar = {"PATO:0000015": "temperature", "PATO:0000146": "cold"}

    def __init__(self, *, down: bool = False) -> None:
        self.down = down

    def has_ontology_sync(self, ontology_id: str) -> bool | None:
        return None if self.down else ontology_id == "pato"

    def get_term_sync(self, term_id: str):
        if self.down:
            raise ConnectionError("the source is not answering")
        label = self.TERMS.get(term_id)
        return LocalTerm(term_id, label) if label else None

    def search_sync(self, query: str, ontology: str | None = None, limit: int = 20):
        if self.down:
            raise ConnectionError("the source is not answering")
        return [
            _PatoHit(term_id, label) for term_id, label in sorted(self.TERMS.items())
        ][:limit]


class _PatoHit:
    """A result carrying the ontology, the way OLS's results do."""

    def __init__(self, term_id: str, label: str) -> None:
        self.term_id = term_id
        self.label = label
        self.ontology = "PATO"
        self.description = None


class _OlsLikeSource:
    """A term source answering as the OLS adapter does: full terms, a listing."""

    TERMS: ClassVar = {
        "PATO:0000015": OntologyTerm(
            term_id="PATO:0000015",
            label="temperature",
            description="A quality of thermal energy",
            ontology="PATO",
            synonyms=["thermal quality"],
        ),
        "GO:0008150": OntologyTerm(
            term_id="GO:0008150", label="biological_process", ontology="GO"
        ),
    }

    def get_term_sync(self, term_id: str) -> OntologyTerm | None:
        known = {
            "http://purl.obolibrary.org/obo/GO_0008150": "GO:0008150",
        }
        return self.TERMS.get(known.get(term_id, term_id))

    def list_ontologies_sync(self, limit: int = 50) -> list[dict[str, str | None]]:
        return [
            {
                "id": "go",
                "title": "Gene Ontology",
                "prefix": "GO",
                "description": "The Gene Ontology",
                "homepage": "http://geneontology.org",
            },
            {
                "id": "pato",
                "title": "Phenotype And Trait Ontology",
                "prefix": "PATO",
                "description": None,
                "homepage": None,
            },
        ][:limit]


class TestOntologyTools:
    """Tests for the ontology lookup tools."""

    @pytest.fixture
    def server(self):
        """Create MCP server instance."""
        return create_server()

    def test_search_ontology_tool_exists(self, server) -> None:
        """Search ontology tool is registered."""
        search_fn = get_tool(server, "search_ontology")
        assert search_fn is not None

    def test_get_ontology_term_tool_exists(self, server) -> None:
        """Get ontology term tool is registered."""
        get_term_fn = get_tool(server, "get_ontology_term")
        assert get_term_fn is not None

    def test_list_ontologies_tool_exists(self, server) -> None:
        """List ontologies tool is registered."""
        list_fn = get_tool(server, "list_ontologies")
        assert list_fn is not None

    def test_suggest_ontology_term_tool_exists(self, server) -> None:
        """Suggest ontology term tool is registered."""
        suggest_fn = get_tool(server, "suggest_ontology_term")
        assert suggest_fn is not None

    def test_search_ontology_returns_results(self, server) -> None:
        """Search returns structured results from whichever source answered.

        Patched at the router, not at OLS's HTTP layer: the tool asks the
        configured sources, and a test that mocked an OLS response would be
        testing an adapter this tool no longer talks to.
        """
        search_fn = get_tool(server, "search_ontology")

        with _answering(_FakeSource()):
            result = search_fn(query="temperature", ontology="pato")
            data = json.loads(result)

            assert data["query"] == "temperature"
            assert data["ontology"] == "pato"
            assert data["total_found"] == 2
            assert len(data["results"]) == 2
            assert data["results"][0]["id"] == "PATO:0000015"
            assert data["results"][0]["label"] == "temperature"
            assert data["results"][0]["ontology"] == "PATO"

    def test_search_ontology_reports_a_source_that_could_not_answer(
        self, server
    ) -> None:
        """A source that fails is reported as not searched, not as no results."""
        search_fn = get_tool(server, "search_ontology")

        with _answering(_FakeSource(down=True)):
            result = search_fn(query="test")
            data = json.loads(result)

            assert data["status"] == "not_searched"
            assert "results" not in data

    def test_a_local_vocabulary_is_searchable_through_the_tool(self, server) -> None:
        """The reason the tool routes: OLS cannot offer a project's own terms."""
        search_fn = get_tool(server, "search_ontology")
        local = LocalVocabulary(
            ontology_id="co_321",
            terms={"CO_321:0000123": "plant height"},
            source="co_321.json",
        )

        with _answering(local):
            data = json.loads(search_fn(query="plant"))

            assert data["results"][0]["id"] == "CO_321:0000123"
            assert data["results"][0]["source"] == "co_321.json"

    def test_get_ontology_term_curie_format(self, server) -> None:
        """Get ontology term accepts CURIE format and reports what OLS holds."""
        get_fn = get_tool(server, "get_ontology_term")

        with _answering(_OlsLikeSource()):
            data = json.loads(get_fn(term_id="PATO:0000015"))

        assert data["id"] == "PATO:0000015"
        assert data["label"] == "temperature"
        assert data["definition"] == "A quality of thermal energy"
        assert data["synonyms"] == ["thermal quality"]
        assert data["is_obsolete"] is False

    def test_get_ontology_term_iri_format(self, server) -> None:
        """Get ontology term accepts IRI format."""
        get_fn = get_tool(server, "get_ontology_term")

        with _answering(_OlsLikeSource()):
            data = json.loads(
                get_fn(term_id="http://purl.obolibrary.org/obo/GO_0008150")
            )

        assert data["id"] == "GO:0008150"
        assert data["label"] == "biological_process"

    def test_get_ontology_term_invalid_format(self, server) -> None:
        """Get ontology term handles invalid format."""
        get_fn = get_tool(server, "get_ontology_term")

        with _answering(_OlsLikeSource()):
            data = json.loads(get_fn(term_id="invalid"))

        assert "Invalid" in data["error"]

    def test_get_ontology_term_not_found(self, server) -> None:
        """Get ontology term handles not found."""
        get_fn = get_tool(server, "get_ontology_term")

        with _answering(_OlsLikeSource()):
            data = json.loads(get_fn(term_id="PATO:9999999"))

        assert "not found" in data["error"].lower()

    def test_list_ontologies_returns_list(self, server) -> None:
        """List ontologies returns structured list."""
        list_fn = get_tool(server, "list_ontologies")

        with _answering(_OlsLikeSource()):
            data = json.loads(list_fn(rows=10))

        assert data["total"] == 2
        assert data["ontologies"][0] == {
            "id": "go",
            "name": "Gene Ontology",
            "prefix": "GO",
            "description": "The Gene Ontology",
            "homepage": "http://geneontology.org",
        }
        assert data["ontologies"][1]["name"] == "Phenotype And Trait Ontology"

    def test_list_ontologies_handles_error(self, server) -> None:
        """No source that lists ontologies is an error, not an empty list."""
        list_fn = get_tool(server, "list_ontologies")

        with _answering(_FakeSource()):
            data = json.loads(list_fn())

        assert "error" in data

    def test_suggest_ontology_term_returns_suggestions(self, server) -> None:
        """Suggestions come from the configured sources."""
        suggest_fn = get_tool(server, "suggest_ontology_term")

        with _answering(_FakeSource()):
            result = suggest_fn(query="temp", ontology="pato")
            data = json.loads(result)

            assert data["query"] == "temp"
            assert data["ontology"] == "pato"
            assert len(data["suggestions"]) == 2
            assert data["suggestions"][0]["label"] == "temperature"

    def _dataset_with_term(self, value: str):
        from metaseed.agent.mcp.server import get_entity_service, set_mcp_state
        from metaseed.session.state import AppState

        set_mcp_state(AppState(profile="miappe", version="1.2"))
        server = create_server()
        svc = get_entity_service()
        inv = svc.create_entity("Investigation", {"unique_id": "INV-1", "title": "I"})
        stu = svc.create_entity(
            "Study",
            {"unique_id": "STU-1", "investigation_id": "INV-1", "title": "S"},
            parent_id=inv["id"],
        )
        svc.create_entity(
            "ObservedVariable",
            {
                "unique_id": "var-1",
                "study_id": "STU-1",
                "name": "plant height",
                "trait_accession_number": value,
            },
            parent_id=stu["id"],
        )
        return server

    def test_validate_ontology_terms_asks_the_router(self) -> None:
        """The tool spoke OLS4's HTTP API directly, so a vocabulary configured
        on the server was invisible to it — the exact bypass the adapter gate
        exists to prevent, reached through a tool the gate did not list."""
        server = self._dataset_with_term("TO:0000207")
        with _answering(
            LocalVocabulary(ontology_id="to", terms={"TO:0000207": "plant height"})
        ):
            out = json.loads(get_tool(server, "validate_ontology_terms")())

        assert out["total_checked"] == 1
        result = out["results"][0]
        assert result["field"] == "trait_accession_number"
        assert result["valid"] is True
        assert result["checked"] is True

    def test_an_outage_is_not_checked_never_invalid(self) -> None:
        """It reported `valid: false` when OLS did not answer — someone else's
        downtime marking a researcher's data wrong, the three-outcome rule
        broken at an MCP boundary."""

        class _Down:
            def get_term_sync(self, term_id):
                raise ConnectionError("EBI is down")

            def has_ontology_sync(self, ontology_id):
                return None

        server = self._dataset_with_term("TO:0000207")
        with _answering(_Down()):
            out = json.loads(get_tool(server, "validate_ontology_terms")())

        result = out["results"][0]
        assert result["checked"] is False
        assert result["valid"] is None
        assert "could not be checked" in (result["message"] or "")

    def test_a_wrong_ontology_is_invalid_with_suggestions(self) -> None:
        server = self._dataset_with_term("PATO:0000001")
        with _answering(
            LocalVocabulary(ontology_id="to", terms={"TO:0000207": "plant height"})
        ):
            out = json.loads(get_tool(server, "validate_ontology_terms")())

        result = out["results"][0]
        assert result["valid"] is False
        assert result["checked"] is True
        assert "PATO" in result["message"]

    def test_search_limits_rows(self, server) -> None:
        """A caller asking for 200 results gets the cap, not 200 requests."""
        search_fn = get_tool(server, "search_ontology")
        recorded: list[int] = []

        class _RecordsLimit:
            def has_ontology_sync(self, ontology_id: str) -> bool | None:
                return None

            def get_term_sync(self, term_id: str):
                return None

            def search_sync(self, query, ontology=None, limit=20):
                recorded.append(limit)
                return []

        with _answering(_RecordsLimit()):
            search_fn(query="test", rows=200)

        assert recorded == [100]


class TestOntologyToolsIntegration:
    """Integration tests for ontology tools (require network)."""

    @pytest.fixture
    def server(self):
        """Create MCP server instance."""
        return create_server()

    @pytest.mark.network
    def test_search_real_api(self, server) -> None:
        """Search using real OLS4 API."""
        search_fn = get_tool(server, "search_ontology")

        result = search_fn(query="drought", ontology="pato", rows=5)
        data = json.loads(result)

        assert "results" in data
        assert data["total_found"] > 0

    @pytest.mark.network
    def test_get_term_real_api(self, server) -> None:
        """Get term using real OLS4 API."""
        get_fn = get_tool(server, "get_ontology_term")

        result = get_fn(term_id="PATO:0000015")
        data = json.loads(result)

        assert data["id"] == "PATO:0000015"
        assert "label" in data

    @pytest.mark.network
    def test_list_ontologies_real_api(self, server) -> None:
        """List ontologies using real OLS4 API."""
        list_fn = get_tool(server, "list_ontologies")

        result = list_fn(rows=10)
        data = json.loads(result)

        assert data["total"] > 0
        assert len(data["ontologies"]) > 0
