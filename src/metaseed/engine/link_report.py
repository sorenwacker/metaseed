"""A dataset's link report: what is not placed, and what is left unlinked.

``metaseed dataset validate-links`` and the MCP tool ``validate_relationships``
print this one report (#754); each had its own check and claimed the other's.

- *unplaced*: an entity at the top of the dataset whose type is not the
  profile's root, so the profile places it under a parent it does not have.
  The command fails on these.
- *warnings*: links the profile makes possible and the dataset leaves unset:
  an empty list of references, an entity of a referenced type nothing points
  at, a container with no child of a type it can hold. Advice; nothing fails.

Every check is derived from the profile's own nested and reference fields.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from metaseed.engine.entity_graph import EntityGraph
    from metaseed.engine.helper import EntityHelper
    from metaseed.engine.node import EntityNode


@dataclass(frozen=True)
class LinkReport:
    """The report; ``to_dict`` is what both surfaces print."""

    unplaced: list[dict[str, str]]
    warnings: list[dict[str, str]]

    def to_dict(self) -> dict[str, Any]:
        """The report as both surfaces print it."""
        return {
            "linked": not self.unplaced,
            "unplaced": self.unplaced,
            "total_warnings": len(self.warnings),
            "warnings": self.warnings,
        }


def link_report(graph: EntityGraph) -> LinkReport:
    """The link report of the entities in ``graph``.

    Args:
        graph: The loaded dataset.

    Returns:
        Its unplaced entities and its link warnings.
    """
    root_type = graph.resolve_profile_spec().root_entity
    unplaced = [
        {"id": node.id, "type": node.entity_type, "label": graph.entity_label(node)}
        for node in graph.get_roots()
        if node.entity_type != root_type
    ]
    referenced = _referenced_values(graph)
    consumers = _consumers_of(graph)
    warnings = [
        {"entity": graph.entity_label(node), "type": node.entity_type, "issue": issue}
        for node in graph.list_entities()
        if (helper := graph.get_helper(node.entity_type))
        for issue in _issues(node, helper, referenced, consumers)
    ]
    return LinkReport(unplaced=unplaced, warnings=warnings)


def _data(node: EntityNode) -> dict[str, Any]:
    return node.instance.model_dump(exclude_none=True) if node.instance else {}


def _consumers_of(graph: EntityGraph) -> dict[str, list[str]]:
    """Per referenced type, the ``Type.field`` names that refer to it."""
    consumers: dict[str, list[str]] = {}
    for entity_type in graph.entities:
        helper = graph.get_helper(entity_type)
        for field, (target, _) in (helper.reference_fields if helper else {}).items():
            consumers.setdefault(target, []).append(f"{entity_type}.{field}")
    return consumers


def _referenced_values(graph: EntityGraph) -> dict[str, set[str]]:
    """Per referenced type, the identifier values some entity refers to."""
    referenced: dict[str, set[str]] = {}
    for node in graph.list_entities():
        helper = graph.get_helper(node.entity_type)
        if not helper:
            continue
        data = _data(node)
        for field, (target, _) in helper.reference_fields.items():
            value = data.get(field)
            if value is None:
                continue
            values = value if isinstance(value, list) else [value]
            referenced.setdefault(target, set()).update(str(v) for v in values)
    return referenced


def _issues(
    node: EntityNode,
    helper: EntityHelper,
    referenced: dict[str, set[str]],
    consumers: dict[str, list[str]],
) -> Iterator[str]:
    """The link warnings of one entity."""
    data = _data(node)
    for field, (target, _) in helper.reference_fields.items():
        if helper.field_info(field).get("type") == "list" and not data.get(field):
            yield f"empty {field} - consider linking {target} entities"
    # Only links that can be made: a nested type this entity does not own
    # cannot be created under it, so reporting it sends an agent after
    # something impossible.
    present = {child.entity_type for child in node.children}
    for child_type in helper.child_fields.values():
        if child_type not in present:
            yield f"no {child_type} linked"
    identifier_field = helper.identifier_field
    if node.entity_type in consumers and identifier_field:
        identifier = data.get(identifier_field)
        if identifier is not None and str(identifier) not in referenced.get(
            node.entity_type, set()
        ):
            names = ", ".join(sorted(set(consumers[node.entity_type])))
            yield f"not referenced by any {names}"
