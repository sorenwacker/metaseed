"""Tree and graph generation for entity visualization.

This module provides functions for generating hierarchical tree structures
and vis.js-compatible graph data from entity stores.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from metaseed.engine.children import instance_data
from metaseed.engine.node import EntityNode
from metaseed.wording import count_of

_LIST_SHOWN_INLINE = 3
"""A list this long or shorter is shown in a tooltip; a longer one as a count."""
_TOOLTIP_FIELDS = 8
"""Fields a tooltip lists before it cuts off."""

if TYPE_CHECKING:
    from metaseed.engine.helper import EntityHelper
    from metaseed.engine.store import EntityStore

__all__ = ["get_tree", "to_graph"]


def get_tree(
    store: EntityStore,
    entities: dict[str, EntityHelper],
    *,
    with_data: bool = False,
) -> list[dict[str, Any]]:
    """Get hierarchical tree for visualization.

    Returns tree structure starting from root nodes, with each node
    containing its children recursively.

    Args:
        store: EntityStore containing the entity instances.
        entities: Dictionary mapping entity type names to EntityHelpers.
        with_data: Also give each node its ``parent_id`` and its stored values
            as ``data``, so a host reads the whole dataset in one call.

    Returns:
        List of dicts representing the tree structure:
        [{"id": "...", "entity_type": "...", "label": "...", "children": [...]}]
    """
    roots = store.get_roots()

    def node_to_dict(node: EntityNode) -> dict[str, Any]:
        # Get label using helper's get_label for consistency
        helper = entities.get(node.entity_type)
        if helper and node.instance:
            label = helper.get_label(node.instance)
        else:
            label = node.label

        tree_node = {
            "id": node.id,
            "entity_type": node.entity_type,
            "label": label,
            "has_children": bool(node.children),
            "children": [node_to_dict(c) for c in node.children],
            "parent_field": node.parent_field,
        }
        if with_data:
            tree_node["parent_id"] = node.parent_id
            tree_node["data"] = instance_data(node.instance)
        return tree_node

    return [node_to_dict(r) for r in roots]


def _truncate(text: str, max_len: int = 25) -> str:
    """``text`` cut to ``max_len`` characters, ending in an ellipsis when cut."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "..."


def _format_value(value: Any, max_len: int = 50) -> str:
    """A field value as one short line of a tooltip; empty when there is none."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, date | datetime):
        return str(value)
    if isinstance(value, list):
        if not value:
            return ""
        if len(value) <= _LIST_SHOWN_INLINE:
            return ", ".join(str(v) for v in value)
        return count_of(len(value), "item")
    if isinstance(value, dict):
        return "[object]"
    text = str(value)
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def _tooltip(entity_type: str, label: str, data: dict[str, Any]) -> str:
    """A node's tooltip: its type and label, then its first filled fields."""
    lines = [f"{entity_type}: {label}"]
    shown = 0
    for key, value in data.items():
        if shown >= _TOOLTIP_FIELDS:
            lines.append("...")
            break
        formatted = _format_value(value)
        if (formatted and not isinstance(value, list)) or (
            isinstance(value, list) and value
        ):
            lines.append(f"{key}: {formatted}")
            shown += 1
    return "\n".join(lines)


def _reference_members(value: Any) -> list[str]:
    """The identifiers a reference field names: one, or each member of a list."""
    if isinstance(value, list):
        return [m for m in value if isinstance(m, str) and m]
    if isinstance(value, str) and value:
        return [value]
    return []


def _nested_reference_ids(value: Any, target: EntityHelper | None) -> list[str]:
    """The identifiers a nested list names: strings, or each record's identifier.

    A record's identifier is read through ``target``, the nested entity's
    helper; without it no record has one and no edge is drawn.
    """
    from metaseed.repositories.helpers import get_identifier

    if not isinstance(value, list):
        return []
    found: list[str] = []
    for item in value:
        if isinstance(item, str):
            found.append(item)
        elif isinstance(item, dict):
            item_id = get_identifier(item, target)
            if item_id:
                found.append(item_id)
    return found


class _GraphBuilder:
    """The nodes and edges of one graph, and what the two passes share."""

    def __init__(self, entities: dict[str, EntityHelper]) -> None:
        self.entities = entities
        self.nodes: list[dict[str, Any]] = []
        self.edges: list[dict[str, Any]] = []
        # Identifier -> node id, for resolving references.
        self.vis_id_of: dict[str, str] = {}
        # Undirected containment pairs, for flagging the reference edges that
        # restate them.
        self.containment: set[frozenset[str]] = set()

    def add_tree(self, node: EntityNode, parent_id: str | None, level: int) -> None:
        """Add ``node``, its containment edge and its subtree."""
        data: dict[str, Any] = {}
        if node.instance and hasattr(node.instance, "model_dump"):
            data = node.instance.model_dump(exclude_none=True)
        helper = self.entities.get(node.entity_type)
        if helper and helper.identifier_field:
            id_value = data.get(helper.identifier_field)
            if id_value:
                self.vis_id_of[str(id_value)] = node.id
        label = helper.get_label(node.instance) if helper else node.label
        self.nodes.append(
            {
                "id": node.id,
                "label": _truncate(label, 25),
                "title": _tooltip(node.entity_type, label, data),
                "group": node.entity_type,
                "level": level,
            }
        )
        if parent_id:
            self.containment.add(frozenset((parent_id, node.id)))
            self.edges.append(
                {"id": f"{parent_id}->{node.id}", "from": parent_id, "to": node.id}
            )
        for child in node.children:
            self.add_tree(child, node.id, level + 1)

    def add_references(self, node: EntityNode) -> None:
        """Add the dashed edges of ``node``'s reference and nested fields."""
        if not node.instance or not hasattr(node.instance, "model_dump"):
            return
        helper = self.entities.get(node.entity_type)
        if not helper:
            return
        data = node.instance.model_dump(exclude_none=True)
        # A list-valued reference is N references: one edge per member (#251).
        for field_name in helper.reference_fields:
            members = _reference_members(data.get(field_name))
            for index, member in enumerate(members):
                target = self.vis_id_of.get(member)
                if not target or target == node.id:
                    continue
                edge = self._dashed(
                    f"{node.id}->{target}:{field_name}[{index}]",
                    node.id,
                    target,
                    field_name,
                )
                if frozenset((node.id, target)) in self.containment:
                    edge["redundant"] = True
                self.edges.append(edge)
        for field_name, nested_type in helper.nested_fields.items():
            ids = _nested_reference_ids(
                data.get(field_name), self.entities.get(nested_type)
            )
            for ref_id in ids:
                target = self.vis_id_of.get(ref_id)
                if target and target != node.id:
                    self.edges.append(
                        self._dashed(
                            f"{node.id}->{target}:{field_name}",
                            node.id,
                            target,
                            field_name,
                        )
                    )

    @staticmethod
    def _dashed(edge_id: str, source: str, target: str, label: str) -> dict[str, Any]:
        return {
            "id": edge_id,
            "from": source,
            "to": target,
            "dashes": True,
            "label": label,
            "font": {"size": 8},
        }


def to_graph(
    store: EntityStore,
    entities: dict[str, EntityHelper],
) -> dict[str, Any]:
    """Export entity graph in vis.js format.

    Builds nodes and edges for visualization. Includes:
    - Containment edges (parent-child, solid lines)
    - Reference edges (entity references, dashed lines, labelled with the
      field name). A ``type: list`` reference contributes one edge per
      member — the one link a containment tree cannot show, since the
      members live elsewhere in it (#251).

    A reference edge whose endpoints already share a containment edge (a
    child naming its parent in a declared field, e.g. ``Study.
    investigation_id``) carries ``"redundant": True``. It is still drawn —
    the reference IS declared, and hiding it would be a UI judgement — but a
    consumer can suppress or style it without re-deriving containment (#251).

    Args:
        store: EntityStore containing the entity instances.
        entities: Dictionary mapping entity type names to EntityHelpers.

    Returns:
        Dictionary with 'nodes' and 'edges' lists for vis.js, and
        'entity_types', every entity type of the profile in specification
        order, so a legend shows a type that has no record yet.
    """
    builder = _GraphBuilder(entities)
    for root in store.get_roots():
        builder.add_tree(root, None, 0)
    for node in store._instances.values():
        builder.add_references(node)
    return {
        "nodes": builder.nodes,
        "edges": builder.edges,
        "entity_types": list(entities),
    }
