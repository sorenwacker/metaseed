"""Validation tools for MCP server."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from metaseed.extraction.core import ExtractionContext
from metaseed.session import datasets as session_datasets
from metaseed.specs.loader import SpecLoadError
from metaseed.utils.json import DateAwareEncoder

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

    from metaseed.agent.mcp.context import ResolveContext
    from metaseed.api.schema import ValidationIssue
    from metaseed.session.state import AppState, TreeNode


def register_validation_tools(mcp: FastMCP, resolve_context: ResolveContext) -> None:
    """Register validation tools with the MCP server.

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
    def validate_extracted(data: str, profile: str, version: str, entity: str) -> str:
        """Validate extracted data against the entity specification.

        Checks required fields, type constraints and field-level validations,
        then runs the profile's validation rules that a single extracted record
        can answer. An error produced by such a rule names it in ``rule``.

        Args:
            data: JSON string of extracted instances.
            profile: Profile name.
            version: Profile version.
            entity: Entity name.

        Returns:
            JSON object with validation results for each instance.
        """
        try:
            instances = json.loads(data)
            if not isinstance(instances, list):
                instances = [instances]

            ctx = ExtractionContext.from_profile(profile, version)
            results = []

            for i, instance in enumerate(instances):
                errors = ctx.validate_instance(instance, entity)
                results.append(
                    {
                        "index": i,
                        "valid": len(errors) == 0,
                        "errors": [
                            {
                                "field": e.field,
                                "message": e.message,
                                "value": e.value,
                                "rule": e.rule,
                            }
                            for e in errors
                        ],
                    }
                )

            return json.dumps(
                {
                    "total": len(instances),
                    "valid": sum(1 for r in results if r["valid"]),
                    "invalid": sum(1 for r in results if not r["valid"]),
                    "results": results,
                },
                indent=2,
            )

        except (json.JSONDecodeError, SpecLoadError) as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def validate_entity(node_id: str) -> str:
        """Validate a single entity against its specification.

        Checks the entity data against all field validations
        and cross-entity rules.

        Args:
            node_id: The entity's node ID.

        Returns:
            JSON with validation results.
        """

        state = current_state()

        try:
            node = state.nodes_by_id.get(node_id)
            if not node:
                return json.dumps({"error": f"Entity not found: {node_id}"})

            # What the one validator reports for this record, references
            # included: checked alone, a record cannot see that the record it
            # names does not exist (#710).
            errors = _issues_by_record(
                session_datasets.validate_open_dataset(
                    state,
                    resolve_context().term_source,
                    resolve_context().adapter_enabled,
                ).issues
            ).get(node.id, [])

            return json.dumps(
                {
                    "id": node.id,
                    "entity_type": node.entity_type,
                    "valid": len(errors) == 0,
                    "errors": errors,
                },
                indent=2,
            )

        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def validate_dataset() -> str:
        """Validate all entities in the current dataset.

        Runs validation on all entities and reports any issues found.

        Returns:
            JSON with validation summary and detailed results.
        """
        state = current_state()

        try:
            checked = session_datasets.validate_open_dataset(
                state,
                resolve_context().term_source,
                resolve_context().adapter_enabled,
            )
            by_record = _issues_by_record(checked.issues)
            results = [
                {
                    "id": node.id,
                    "entity_type": node.entity_type,
                    "label": node.label,
                    "valid": not by_record.get(node.id),
                    "errors": by_record.get(node.id, []),
                }
                for node in _walk(state.entity_tree)
            ]
            known = {entry["id"] for entry in results}
            dataset_errors = [
                error
                for record, errors in by_record.items()
                if record not in known
                for error in errors
            ]

            return json.dumps(
                {
                    "total": len(results),
                    "valid": sum(1 for r in results if r["valid"]),
                    "invalid": sum(1 for r in results if not r["valid"]),
                    "results": results,
                    "dataset_errors": dataset_errors,
                    # What could not be checked, such as a term while its
                    # source was down: not counted against a record.
                    "not_checked": [
                        {
                            "id": warning.entity_id,
                            "field": warning.field,
                            "message": warning.message,
                            "rule": warning.rule,
                        }
                        for warning in checked.warnings
                    ],
                },
                indent=2,
                cls=DateAwareEncoder,
            )

        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def validate_relationships() -> str:
        """Report the dataset's links: entities not placed, links left unset.

        Unlike validate_dataset (per-entity field rules), this reports links
        the profile makes possible, so datasets come out connected rather
        than flat; derived from the active profile's nested and reference
        fields. The same report as ``metaseed dataset validate-links``.

        - unplaced: entities at the top of the dataset whose type the profile
          places under a parent
        - warnings: empty list-reference fields, entities of a referenced type
          that nothing points at, containers with no child of a type they can
          hold

        Returns:
            JSON with linked, unplaced, total_warnings and a warnings list of
            {entity, type, issue}.
        """
        from metaseed.engine.link_report import link_report

        state = current_state()

        try:
            report = link_report(state.get_or_create_facade())
            return json.dumps(report.to_dict(), indent=2, cls=DateAwareEncoder)

        except Exception as e:
            return json.dumps({"error": str(e)})


def _issues_by_record(issues: list[ValidationIssue]) -> dict[str, list[dict[str, str]]]:
    """The one validator's issues on the session's dataset, by record.

    From ``validate_open_dataset``: ``MetaseedClient.validate()`` on the
    session's facade -- the per-entity checks against its own spec, ontology
    terms included, then references, declared uniqueness and reference cycles
    (docs/specification/system-specification.md). The same call the Validate
    button makes, through the one module that wraps a facade (ADR 008). An
    issue that names no record is listed under the empty key.
    """
    grouped: dict[str, list[dict[str, str]]] = {}
    for issue in issues:
        grouped.setdefault(issue.entity_id or "", []).append(
            {
                "field": issue.field,
                "message": issue.message,
                "rule": issue.rule,
                "kind": issue.kind,
            }
        )
    return grouped


def _walk(nodes: list[TreeNode]) -> list[TreeNode]:
    """Every node of the tree, parents before their children."""
    walked: list[TreeNode] = []
    for node in nodes:
        walked.append(node)
        walked.extend(_walk(node.children))
    return walked
