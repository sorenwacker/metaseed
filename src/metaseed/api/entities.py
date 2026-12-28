"""Public API entity types for metaseed.

This module provides clean domain objects for entities and entity nodes.
These types provide a stable public interface that wraps internal types.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(slots=True)
class Entity:
    """A metadata entity instance.

    Clean public representation of an entity with its data and metadata.
    Wraps internal entity representations to provide a stable API.

    Attributes:
        id: Unique identifier for this entity instance.
        entity_type: Type of entity (e.g., "Investigation", "Study").
        data: Entity field values as a dictionary.
        parent_id: ID of parent entity if this entity has a parent.
        undeclared: Stored values under field names the profile does not
            define; kept and written back, and reported by validation.
    """

    id: str
    entity_type: str
    data: dict[str, Any]
    parent_id: str | None = None
    undeclared: dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        """Derive a display label from entity data.

        Uses the first non-empty string value from the data.
        """
        for value in self.data.values():
            if isinstance(value, str) and value:
                return str(value)[:50]
        return f"New {self.entity_type}"

    def get(self, field: str, default: Any = None) -> Any:
        """Get a field value from the entity data.

        Args:
            field: Field name to retrieve.
            default: Value to return if field not present.

        Returns:
            Field value or default.
        """
        return self.data.get(field, default)

    def __getitem__(self, field: str) -> Any:
        """Get a field value using subscript notation.

        Args:
            field: Field name to retrieve.

        Returns:
            Field value.

        Raises:
            KeyError: If field not found.
        """
        return self.data[field]


@dataclass(slots=True)
class EntityNode:
    """A node in the entity tree.

    Represents an entity with its hierarchical position and children.
    Used for tree visualization and navigation.

    Attributes:
        id: Unique identifier for this node.
        entity_type: Type of entity.
        label: Display label for the node.
        has_children: Whether this node has children.
        children: List of child nodes (lazy-loaded in some contexts).
        parent_field: The parent field that holds this node (ADR 006), or
            None for a root or a node linked only by its own reference field.
        parent_id: The id of the node this one sits under, or None for a root.
        data: The record's stored values, read-only (ADR 008). Filled by
            ``MetaseedClient.get_tree``; empty where a view leaves them out.
    """

    id: str
    entity_type: str
    label: str
    has_children: bool = False
    children: list[EntityNode] = field(default_factory=list)
    parent_field: str | None = None
    parent_id: str | None = None
    data: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def to_dict(self) -> dict[str, Any]:
        """Convert node to dictionary for serialization.

        Returns:
            Dictionary representation of the node tree.
        """
        return {
            "id": self.id,
            "entity_type": self.entity_type,
            "label": self.label,
            "has_children": self.has_children,
            "parent_field": self.parent_field,
            "children": [c.to_dict() for c in self.children],
        }
