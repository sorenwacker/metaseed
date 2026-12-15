"""Ontology lookup tools for the MCP server.

Every tool answers from the term sources the call's context holds -- local
vocabularies first, OLS4 among them. Only the OLS adapter
(``metaseed.services.ontology``) speaks OLS4's HTTP API, so the configured
address, the cache and the rate limit apply to every tool (#700).
"""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

    from metaseed.agent.mcp.context import ResolveContext
    from metaseed.agent.mcp.ui_session import AppState

logger = logging.getLogger(__name__)


def _not_searched(query: str, ontology: str | None, exc: Exception) -> str:
    """The answer to a search no term source could be asked.

    Not an empty result list: that would tell the agent nothing matches,
    when the service that would know was down.
    """
    return json.dumps(
        {
            "query": query,
            "ontology": ontology,
            "status": "not_searched",
            "reason": str(exc),
        },
        indent=2,
    )


def register_ontology_tools(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    mcp: FastMCP, resolve_context: ResolveContext
) -> None:
    """Register ontology lookup tools with the MCP server.

    Lookups ask the context's term sources and need no session, but ``validate_ontology_terms``
    checks the active dataset's terms, so this registrar is not stateless
    despite looking it.

    Args:
        mcp: FastMCP server instance.
        resolve_context: Returns the context for the call being served.
    """

    def current_state() -> AppState:
        """The state of the session this call is serving.

        Named to avoid colliding with the ``state`` locals several tools use.
        """
        return resolve_context().state

    @mcp.tool()
    def search_ontology(query: str, ontology: str | None = None, rows: int = 10) -> str:
        """Search the configured ontology sources for terms matching a query.

        Searches across term labels and, where the source offers it, synonyms
        and descriptions. Use this to find ontology terms when you know what
        concept you are looking for but not the exact term ID.

        OLS4 is one source. Vocabularies configured locally are searched first,
        so a project's own terms are findable here too.

        Args:
            query: Search query (e.g., "drought", "plant growth").
            ontology: Optional ontology ID to restrict search (e.g., "pato", "go", "obi").
                If not provided, searches across all configured sources.
            rows: Maximum number of results to return (default: 10, max: 100).

        Returns:
            JSON with search results including term IDs, labels, and which
            source answered, or ``status: not_searched`` when no source could
            be asked.
        """
        from metaseed.services.term_check import TermSourceUnavailableError

        rows = min(max(1, rows), 100)
        try:
            hits = resolve_context().term_source.search_sync(query, ontology, rows)
        except TermSourceUnavailableError as exc:
            return _not_searched(query, ontology, exc)

        return json.dumps(
            {
                "query": query,
                "ontology": ontology,
                "total_found": len(hits),
                "results": [
                    {
                        "id": hit.id,
                        "label": hit.label,
                        "ontology": hit.ontology,
                        "description": hit.description,
                        "source": hit.source,
                    }
                    for hit in hits
                ],
            },
            indent=2,
        )

    @mcp.tool()
    def get_ontology_term(term_id: str) -> str:
        """Get detailed information about an ontology term by its ID.

        Retrieves the label, definition, synonyms, obsolescence and OBO
        namespace from the configured sources.

        The term_id can be in CURIE format (PREFIX:ID) or a full IRI.

        Args:
            term_id: Term identifier in CURIE format (e.g., "PATO:0000015", "GO:0008150")
                or full IRI (e.g., "http://purl.obolibrary.org/obo/PATO_0000015").

        Returns:
            JSON with term details including label, description, and synonyms.
        """
        from metaseed.services.ontology import OntologyTerm
        from metaseed.services.term_check import (
            TermSourceUnavailableError,
            ontology_of,
        )

        try:
            found = resolve_context().term_source.get_term_sync(term_id)
        except TermSourceUnavailableError as exc:
            # Not "not found": the sources that would know did not answer, and
            # an outage is no verdict on the term.
            return json.dumps(
                {
                    "checked": False,
                    "error": (
                        f"'{term_id}' could not be checked: the ontology "
                        f"service did not answer ({exc})."
                    ),
                },
                indent=2,
            )
        if found is None:
            if ontology_of(term_id) is None:
                return json.dumps({"error": f"Invalid term ID format: {term_id}"})
            return json.dumps({"error": f"Term not found: {term_id}"})
        if not isinstance(found, OntologyTerm):
            # A local vocabulary's term: it knows the id and label only.
            return json.dumps(
                {
                    "id": getattr(found, "id", term_id),
                    "label": getattr(found, "label", ""),
                    "source": type(found).__name__,
                },
                indent=2,
            )

        result: dict[str, Any] = {
            "id": found.term_id,
            "label": found.label,
            "ontology": found.ontology,
            "iri": found.iri,
            "is_obsolete": found.is_obsolete,
        }
        if found.description:
            result["definition"] = found.description
        if found.synonyms:
            result["synonyms"] = found.synonyms
        if found.namespace:
            result["namespace"] = found.namespace
        return json.dumps(result, indent=2)

    @mcp.tool()
    def list_ontologies(rows: int = 50) -> str:
        """List the ontologies the configured sources can search.

        Asks the first source that lists ontologies (OLS4, unless a host
        configured another), so the list matches what ``search_ontology`` asks.
        Use this to discover what ontologies are available for searching.

        Args:
            rows: Maximum number of ontologies to return (default: 50, max: 500).

        Returns:
            JSON with list of ontologies including ID, name, and description.
        """
        from metaseed.services.term_check import TermSourceUnavailableError

        rows = min(max(1, rows), 500)
        try:
            listed = resolve_context().term_source.list_ontologies_sync(limit=rows)
        except TermSourceUnavailableError as exc:
            return json.dumps(
                {
                    "checked": False,
                    "error": f"the ontology service did not answer ({exc}).",
                },
                indent=2,
            )
        except LookupError as exc:
            return json.dumps({"error": str(exc)})

        results = []
        for entry in listed:
            result = {
                "id": entry.get("id"),
                "name": entry.get("title") or entry.get("prefix"),
                "prefix": entry.get("prefix"),
            }
            if entry.get("description"):
                result["description"] = entry["description"]
            if entry.get("homepage"):
                result["homepage"] = entry["homepage"]
            results.append(result)

        return json.dumps({"total": len(results), "ontologies": results}, indent=2)

    @mcp.tool()
    def suggest_ontology_term(query: str, ontology: str | None = None) -> str:
        """Get autocomplete suggestions for ontology terms.

        Provides fast suggestions as you type, useful for building
        autocomplete functionality or quickly finding term matches. Asks the
        configured sources, so a project's own vocabulary is suggested too.

        Args:
            query: Partial term to get suggestions for (e.g., "drou" for drought).
            ontology: Optional ontology ID to restrict suggestions (e.g., "pato", "go").

        Returns:
            JSON with suggested terms including IDs and labels, or
            ``status: not_searched`` when no source could be asked.
        """
        from metaseed.services.term_check import TermSourceUnavailableError

        try:
            hits = resolve_context().term_source.search_sync(query, ontology, 10)
        except TermSourceUnavailableError as exc:
            return _not_searched(query, ontology, exc)

        return json.dumps(
            {
                "query": query,
                "ontology": ontology,
                "suggestions": [
                    {
                        "id": hit.id,
                        "label": hit.label,
                        "ontology": hit.ontology,
                        "source": hit.source,
                    }
                    for hit in hits
                ],
            },
            indent=2,
        )

    @mcp.tool()
    def validate_ontology_terms() -> str:
        """Check ontology_term field values against the configured term sources.

        For every ontology_term field that has a value, asks the application's
        term router (local vocabularies first, then OLS) whether the value is a
        real term in the ontologies the field declares, and within the branch
        it declares if any. Three outcomes per value, never two:

        - ``valid: true`` — confirmed a term where the field allows.
        - ``valid: false`` — demonstrably wrong, with a message saying why and
          suggested replacements.
        - ``checked: false`` (``valid: null``) — nobody could say: the service
          did not answer, or no configured source carries the ontology. An
          outage must never be reported as invalid data.

        Returns:
            JSON with total_checked and results of {entity, type, field, value,
            valid, checked, message, suggestions:[{id, label, source}]}.
        """
        from metaseed.services.term_check import Outcome, check_term

        session = current_state()
        try:
            facade = session.get_or_create_facade()
            source = resolve_context().term_source
            results = []
            for node in session.nodes_by_id.values():
                helper = facade.get_helper(node.entity_type)
                if not helper or not node.instance:
                    continue
                data = node.instance.model_dump(exclude_none=True)
                for field in helper.all_fields:
                    info = helper.field_info(field)
                    if info.get("type") != "ontology_term":
                        continue
                    value = data.get(field)
                    if not value or not isinstance(value, str):
                        continue

                    ontologies = info.get("ontologies")
                    verdict = check_term(
                        value, ontologies, source, within=info.get("within")
                    )

                    suggestions: list[dict[str, Any]] = []
                    if verdict.is_problem:
                        # Only a wrong value needs replacements; suggesting
                        # alternatives for a term nobody could check would
                        # read as doubt the check has not earned.
                        try:
                            hits = source.search_sync(
                                value,
                                ",".join(o.lower() for o in ontologies)
                                if ontologies
                                else None,
                                5,
                            )
                        except Exception:
                            hits = []
                        suggestions = [
                            {"id": h.id, "label": h.label, "source": h.source}
                            for h in hits
                        ]

                    checked = verdict.outcome is not Outcome.NOT_CHECKED
                    results.append(
                        {
                            "entity": node.label or node.id,
                            "type": node.entity_type,
                            "field": field,
                            "value": value,
                            "valid": (verdict.outcome is Outcome.OK)
                            if checked
                            else None,
                            "checked": checked,
                            "message": verdict.message,
                            "suggestions": suggestions,
                        }
                    )

            return json.dumps(
                {"total_checked": len(results), "results": results}, indent=2
            )
        except Exception as e:
            return json.dumps({"error": str(e)})
