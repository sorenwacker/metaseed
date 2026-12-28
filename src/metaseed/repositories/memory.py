"""In-memory entity repository implementation.

Wraps an entity tree (the editor's ``AppState``) as an EntityRepository for use
with EntityService. The tree is taken as the :class:`EntityTreeState` protocol,
not as an import of the UI's class, so the data layer stays independent of the
web app (ADR 004).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Self

from metaseed.api import EntityNotFoundError
from metaseed.repositories.base import (
    EntityData,
    EntityRepository,
    EntityTreeNode,
    EntityTreeState,
)
from metaseed.repositories.helpers import normalize_reference_fields

if TYPE_CHECKING:
    from collections.abc import Callable


class MemoryEntityRepository(EntityRepository):
    """In-memory repository adapter for an entity tree.

    This adapter allows existing state-based code to work with the
    EntityService while providing a clean repository interface.
    """

    def __init__(
        self: Self,
        state: EntityTreeState,
        on_change: Callable[[Any], object] | None = None,
    ) -> None:
        """Initialize with the state to wrap.

        Args:
            state: The entity tree to wrap.
            on_change: Optional callback invoked with the state after each
                create/update/delete. The composition root wires this to the
                UI's ``auto_save`` so the data layer need not import the UI;
                its parameter is therefore typed by whoever wires it, not here.
                Its return value is ignored.
        """
        self._state = state
        self._on_change = on_change

    def list_entities(self: Self, entity_type: str | None = None) -> list[EntityData]:
        """List all entities from the wrapped state."""
        result: list[EntityData] = []

        def collect(node: EntityTreeNode) -> None:
            if entity_type is None or node.entity_type == entity_type:
                result.append(self._node_to_entity(node, include_children=False))
            for child in node.children:
                collect(child)

        for node in self._state.entity_tree:
            collect(node)

        return result

    def get_entity(self: Self, entity_id: str) -> EntityData | None:
        """Get an entity from the wrapped state."""
        node = self._state.nodes_by_id.get(entity_id)
        if not node:
            return None

        return self._node_to_entity(node)

    def create_entity(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        parent_id: str | None = None,
        parent_field: str | None = None,
    ) -> EntityData:
        """Create an entity in the wrapped state."""
        client = self._state.get_or_create_client()

        schema = client.get_entity_schema(entity_type)
        # The schema resolves the name case-insensitively; adopt what it
        # resolved. Everything below, the parent-child check, the reference
        # lookups, storage and every later lookup, compares canonical spec
        # names with `==`, so keeping the caller's spelling rejected valid
        # children and, where the parent was mis-cased, mis-linked them
        # without an error.
        entity_type = schema.name

        # Normalize reference fields (convert embedded objects to IDs)
        data = normalize_reference_fields(data, schema, client.get_entity_schema)

        # The client's lookup, asked before creating: the containment check
        # below needs the parent (#736).
        if not parent_id:
            parent_id = client.parent_named_by(entity_type, data)

        if parent_id:
            parent = self._state.nodes_by_id.get(parent_id)
            if parent is None:
                raise EntityNotFoundError(parent_id)

            valid_child_types = list(
                client.get_entity_schema(parent.entity_type).child_fields.values()
            )
            if entity_type not in valid_child_types:
                raise ValueError(
                    f"Invalid parent: {parent.entity_type} cannot contain {entity_type}. "
                    f"Valid child types: {valid_child_types or 'none'}"
                )

        # The client fills the child's reference to the parent, chooses the
        # parent field and rejects an ambiguous one (ADR 006); the child is
        # then named in the field it recorded.
        node = self._state.add_node(
            entity_type, data, parent_id=parent_id, parent_field=parent_field
        )
        if parent_id:
            client.name_in_parent(node.id)
            self._state.invalidate_cache()
            node = self._state.nodes_by_id[node.id]

        if self._on_change is not None:
            self._on_change(self._state)

        return self._node_to_entity(node, include_children=False)

    def update_entity(self: Self, entity_id: str, data: dict[str, Any]) -> EntityData:
        """Update an entity in the wrapped state."""
        node = self._state.nodes_by_id.get(entity_id)
        if not node:
            raise ValueError(f"Entity not found: {entity_id}")

        client = self._state.get_or_create_client()
        schema = client.get_entity_schema(node.entity_type)

        # Normalize reference fields in update data (convert embedded objects to IDs)
        data = normalize_reference_fields(data, schema, client.get_entity_schema)

        updated = self._state.update_node(entity_id, {**node.data, **data})

        if self._on_change is not None:
            self._on_change(self._state)

        # Serialize the post-update node; the original `node` still references
        # the pre-update instance and would return stale data.
        return self._node_to_entity(updated or node, include_children=False)

    def delete_entity(self: Self, entity_id: str) -> bool:
        """Delete an entity from the wrapped state."""
        result = self._state.delete_node(entity_id)
        if result and self._on_change is not None:
            self._on_change(self._state)
        return result

    def get_tree(self: Self) -> list[EntityData]:
        """Get the tree from the wrapped state."""
        return [self._node_to_entity(n) for n in self._state.entity_tree]

    def get_profile(self: Self) -> str:
        """Get the profile from the wrapped state."""
        return self._state.profile

    def get_version(self: Self) -> str | None:
        """Get the version from the wrapped state."""
        return self._state.version

    def set_profile(self: Self, profile: str, version: str | None = None) -> None:
        """Start an empty dataset of ``profile`` in the wrapped state.

        A profile's records cannot be read through another's, so the records
        of the one before go with it, as on every other way a dataset opens.
        """
        self._state.open_dataset(profile, version)

    def _node_to_entity(
        self: Self, node: EntityTreeNode, include_children: bool = True
    ) -> EntityData:
        """Convert a tree node to EntityData.

        Args:
            node: Tree node to convert.
            include_children: Whether to recursively include children.

        Returns:
            EntityData representation of the node.
        """
        data = dict(node.data)

        return EntityData(
            id=node.id,
            entity_type=node.entity_type,
            label=node.label,
            data=data,
            parent_id=node.parent_id,
            parent_field=node.parent_field,
            children=[self._node_to_entity(c) for c in node.children]
            if include_children
            else [],
        )
