"""Entity storage and management.

This module provides the EntityStore class for CRUD operations on entity
instances, relationship resolution, and serialization; reading the flat stored
format is in :mod:`metaseed.engine.flat_format`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Self

from pydantic import BaseModel

from metaseed.engine.children import instance_data
from metaseed.engine.flat_format import (
    FlatFormatReader,
    generate_node_id,
    reference_value,
)
from metaseed.engine.linking import link_child, unlink_child
from metaseed.engine.node import IDENTIFIER_FIELDS, EntityNode
from metaseed.engine.parent_links import ParentLinkReplaced, RelinkSink

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from metaseed.engine.helper import EntityHelper

__all__ = ["EntityStore"]


class EntityStore(FlatFormatReader):
    """Storage and management for entity instances.

    Handles CRUD operations, relationship resolution, and serialization
    of entity instances. Uses an index for fast lookups by identifier fields.

    Attributes:
        _instances: Dictionary mapping node IDs to EntityNodes.
        _index: Dictionary mapping identifier values to node IDs.
    """

    def __init__(
        self: Self,
        helper_getter: Callable[[str], EntityHelper],
        instance_creator: Callable[[str, dict[str, Any]], BaseModel],
    ) -> None:
        """Initialize the entity store.

        Args:
            helper_getter: Function to get EntityHelper by entity type name.
            instance_creator: Function to create validated model instances.
        """
        self._instances: dict[str, EntityNode] = {}
        self._index: dict[str, str] = {}  # identifier value -> node_id
        # (entity type, identifier value) -> node_id. A value alone may name
        # records of several types; a lookup that knows the type must not
        # cross it (ADR 006).
        self._typed_index: dict[tuple[str, str], str] = {}
        self._get_helper = helper_getter
        self._create_instance_callback = instance_creator

    def _create_instance(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        skip_validation: bool = False,
    ) -> BaseModel:
        """Create a model instance.

        Args:
            entity_type: Type of entity.
            data: Field values for the entity.
            skip_validation: If True, skip Pydantic validation.

        Returns:
            Model instance.
        """
        if skip_validation:
            helper = self._get_helper(entity_type)
            return helper.create(skip_validation=True, **data)
        return self._create_instance_callback(entity_type, data)

    def add_entity(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        node_id: str | None = None,
        parent_id: str | None = None,
        skip_validation: bool = False,
        parent_field: str | None = None,
        on_relink: RelinkSink | None = None,
    ) -> EntityNode:
        """Add an entity instance and auto-link to parent via reference fields.

        This method creates an EntityNode, validates the data against the schema,
        and automatically establishes parent-child relationships by examining
        reference fields in the entity data.

        Args:
            entity_type: Type of entity (e.g., "Study", "Sample").
            data: Field values for the entity.
            node_id: Optional node ID. If not provided, generates an 8-character
                hex id.
            parent_id: Optional explicit parent node ID. If not provided,
                      attempts to resolve parent via reference fields.
            skip_validation: If True, skip Pydantic validation. Use for
                progressive editing where entities are saved with incomplete data.
            parent_field: The parent field the entity goes into, recorded on the
                node. Required when the parent holds the type in several fields.

        Returns:
            The created EntityNode.

        Raises:
            AttributeError: If entity_type is not found in this profile.
            UnknownParentError: If no node has ``parent_id``; nothing is stored.
            ParentFieldChoiceError: If ``parent_field`` is ambiguous or does
                not hold the type.

        Example:
            >>> store.add_entity("Study", {"alias": "s1", "title": "My Study"})
            >>> store.add_entity("Sample", {"alias": "sam1", "study_ref": "s1", ...})
            >>> # Sample is auto-linked to Study via study_ref
        """
        # Under an explicit parent the child's parent link (e.g. investigation_id)
        # is the parent's value, whatever the caller sent (#879); set before
        # validation, so a required link is not reported missing.
        # Decide the parent field before anything is stored: an ambiguous or
        # wrong field must not leave a half-linked node behind (ADR 006).
        chosen_field = (
            self._choose_parent_field(parent_id, entity_type, parent_field)
            if parent_id is not None
            else None
        )
        if parent_id is not None and parent_id in self._instances:
            data = self._with_parent_links(
                entity_type, data, self._instances[parent_id], on_relink
            )

        instance = self._create_instance(entity_type, data, skip_validation)

        # Resolve parent: explicit parent_id takes precedence, then reference fields
        resolved_parent_id = parent_id
        if resolved_parent_id is None:
            resolved_parent_id = self.parent_from_references(entity_type, data)

        node = EntityNode(
            id=node_id or generate_node_id(),
            entity_type=entity_type,
            instance=instance,
            parent_id=resolved_parent_id,
        )

        self._instances[node.id] = node

        # A parent resolved from reference fields is one the store holds; an
        # explicit one was checked above.
        if resolved_parent_id and resolved_parent_id in self._instances:
            link_child(self._instances[resolved_parent_id], node, chosen_field)

        # Index by every identifier field (common + entity-specific) for lookups
        for id_field in self._get_identifier_fields(entity_type):
            id_value = data.get(id_field)
            if id_value:
                self._index_identifier(entity_type, str(id_value), node.id)

        return node

    def _choose_parent_field(
        self: Self, parent_id: str, child_type: str, requested: str | None
    ) -> str | None:
        """The field of ``parent_id`` a new ``child_type`` goes into (ADR 006).

        Raises:
            UnknownParentError: If no node has ``parent_id``.
            ParentFieldChoiceError: If no single field of the parent takes it.
        """
        from metaseed.engine.linking import UnknownParentError, choose_parent_field

        parent = self._instances.get(parent_id)
        if parent is None:
            raise UnknownParentError(parent_id)
        try:
            helper = self._get_helper(parent.entity_type)
        except (KeyError, AttributeError):
            return None
        return choose_parent_field(helper, child_type, requested)

    def _child_refs(self: Self, child: EntityNode) -> set[str]:
        """Every identifier value a parent field may use to name ``child``."""
        data = child.instance.model_dump(mode="json") if child.instance else {}
        refs = {
            str(v)
            for f in self._get_identifier_fields(child.entity_type)
            if (v := data.get(f)) not in (None, "")
        }
        return refs or {child.id}

    def _recover_parent_field(
        self: Self, parent: EntityNode, child: EntityNode
    ) -> None:
        """Fill ``child.parent_field`` for data saved before it was recorded."""
        from metaseed.engine.linking import field_naming_child

        if child.parent_field is not None or parent.instance is None:
            return
        try:
            helper = self._get_helper(parent.entity_type)
        except (KeyError, AttributeError):
            return
        child.parent_field = field_naming_child(
            helper,
            parent.instance.model_dump(mode="json"),
            child.entity_type,
            self._child_refs(child),
        )
        if child.parent_field is None:
            candidates = sorted(
                name
                for name, target in helper.child_fields.items()
                if target == child.entity_type
            )
            if len(candidates) > 1:
                logger.warning(
                    "%s %s is under %s but no field names it; it belongs to one "
                    "of %s. Name it in the parent field or re-save with "
                    "_parent_field.",
                    child.entity_type,
                    child.id,
                    parent.entity_type,
                    ", ".join(candidates),
                )

    def _index_identifier(
        self: Self, entity_type: str, value: str, node_id: str
    ) -> None:
        """Make ``node_id`` resolvable by ``value``, with and without its type."""
        self._index[value] = node_id
        self._typed_index[(entity_type, value)] = node_id

    def _unindex_identifier(
        self: Self, entity_type: str, value: str, node_id: str
    ) -> None:
        """Drop ``value``'s entries where they still point at ``node_id``."""
        if self._index.get(value) == node_id:
            del self._index[value]
        if self._typed_index.get((entity_type, value)) == node_id:
            del self._typed_index[(entity_type, value)]

    def parent_from_references(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
    ) -> str | None:
        """Find parent node via reference fields.

        Examines the entity's reference fields (e.g., study_ref, sample_ref)
        and looks up the referenced entity in the index. The one lookup:
        ``add_entity`` uses it for an entity created with no parent, and a
        caller that must know the parent before creating asks it here.

        Args:
            entity_type: Type of entity being created.
            data: Entity data containing potential reference field values.

        Returns:
            Parent node ID if found, None otherwise.
        """
        try:
            helper = self._get_helper(entity_type)
        except (KeyError, AttributeError):
            return None

        references = helper.reference_fields
        for field_name in references:
            ref_value = data.get(field_name)
            if not ref_value:
                continue
            target = references[field_name] if isinstance(references, dict) else None
            if target is not None:
                # The reference names its target type; a record of another
                # type that shares the value is not its parent (ADR 006).
                node_id = self._typed_index.get((target[0], str(ref_value)))
                if node_id:
                    return node_id
                continue
            if str(ref_value) in self._index:
                return self._index[str(ref_value)]

        return None

    def _with_parent_links(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        parent: EntityNode,
        on_relink: RelinkSink | None = None,
    ) -> dict[str, Any]:
        """``data`` with its parent links set from ``parent`` (#879).

        The inverse of :meth:`parent_from_references`: the link fields and the
        parent value each copies come from
        :meth:`~metaseed.engine.helper.EntityHelper.parent_links`, chosen by
        what a field references, never by its name. A link the parent has no
        value for is left as it is.

        Args:
            entity_type: The record's type.
            data: The record's values.
            parent: The node the record sits under.
            on_relink: Receives each value the parent's replaced.

        Returns:
            ``data``, or a copy with the links set.
        """
        try:
            helper = self._get_helper(entity_type)
        except (KeyError, AttributeError):
            return data
        updated = dict(data)
        for field, target in helper.parent_links(parent.entity_type).items():
            value = getattr(parent.instance, target, None)
            if value in (None, ""):
                continue
            old = updated.get(field)
            if (
                on_relink is not None
                and old not in (None, "")
                and str(old) != str(value)
            ):
                record = next(
                    (
                        str(updated[f])
                        for f in self._get_identifier_fields(entity_type)
                        if updated.get(f)
                    ),
                    entity_type,
                )
                on_relink(ParentLinkReplaced(entity_type, record, field, old, value))
            updated[field] = value
        return updated

    def relink(
        self: Self, node: EntityNode, on_relink: RelinkSink | None = None
    ) -> None:
        """Set ``node``'s parent links from the node it sits under (#879).

        Args:
            node: The record; one without a parent is left as it is.
            on_relink: Receives each value the parent's replaced.
        """
        parent = self._instances.get(node.parent_id) if node.parent_id else None
        if parent is None or node.instance is None:
            return
        data = instance_data(node.instance)
        updated = self._with_parent_links(node.entity_type, data, parent, on_relink)
        changed = {k: v for k, v in updated.items() if data.get(k) != v}
        if changed:
            node.instance = node.instance.model_copy(update=changed)

    def _get_identifier_fields(self: Self, entity_type: str) -> list[str]:
        """Get all identifier fields for an entity type.

        Combines common identifier fields with entity-specific identifier field.

        Args:
            entity_type: Type of entity.

        Returns:
            List of identifier field names.
        """
        fields = list(IDENTIFIER_FIELDS)
        try:
            helper = self._get_helper(entity_type)
            if helper.identifier_field and helper.identifier_field not in fields:
                fields.append(helper.identifier_field)
        except (KeyError, AttributeError):
            pass
        return fields

    def get_entity(self: Self, node_id: str) -> EntityNode | None:
        """Get an entity node by its ID.

        Args:
            node_id: The node ID to look up.

        Returns:
            EntityNode if found, None otherwise.
        """
        return self._instances.get(node_id)

    def get_entity_by_ref(
        self: Self, ref_value: str, entity_type: str | None = None
    ) -> EntityNode | None:
        """Get an entity node by its reference value (alias/unique_id).

        Args:
            ref_value: The alias or unique_id to look up.
            entity_type: The type the record must have. An identifier value
                can belong to records of several types; without a type the
                most recently indexed record carrying the value is returned.

        Returns:
            EntityNode if found, None otherwise.
        """
        node_id = (
            self._typed_index.get((entity_type, ref_value))
            if entity_type
            else self._index.get(ref_value)
        )
        if node_id:
            return self._instances.get(node_id)
        return None

    def update_entity(
        self: Self,
        node_id: str,
        data: dict[str, Any],
        skip_validation: bool = False,
    ) -> EntityNode | None:
        """Update an existing entity's data.

        Args:
            node_id: ID of the node to update.
            data: New field values.
            skip_validation: If True, skip Pydantic validation.

        Returns:
            Updated EntityNode if found, None otherwise.

        Raises:
            ValidationError: If the data is refused; the entity and its
                identifier index are left unchanged.
        """
        node = self._instances.get(node_id)
        if not node:
            return None

        id_fields_to_check = self._get_identifier_fields(node.entity_type)

        # A placed record's parent link is its parent's value, whatever the
        # caller sent (#879).
        parent = self._instances.get(node.parent_id) if node.parent_id else None
        if parent is not None:
            data = self._with_parent_links(node.entity_type, data, parent)

        # Validate before touching the index: a refused update must leave the
        # entity reachable by the identifiers it still has.
        new_instance = self._create_instance(node.entity_type, data, skip_validation)

        # Remove old index entries
        old_data = (
            node.instance.model_dump() if hasattr(node.instance, "model_dump") else {}
        )
        for id_field in id_fields_to_check:
            old_value = old_data.get(id_field)
            if old_value:
                self._unindex_identifier(node.entity_type, str(old_value), node_id)

        node.instance = new_instance

        # Add new index entries
        for id_field in id_fields_to_check:
            new_value = data.get(id_field)
            if new_value:
                self._index_identifier(node.entity_type, str(new_value), node_id)

        # The children's links follow a renamed parent.
        for child in node.children:
            self.relink(child)

        return node

    def remove_undeclared(self: Self, node_id: str, field: str) -> bool:
        """Remove a value stored under a field the profile does not define.

        Args:
            node_id: ID of the node.
            field: The undeclared field name.

        Returns:
            True if the value was removed, False if the node or value is absent.
        """
        node = self._instances.get(node_id)
        if node is None or field not in node.undeclared:
            return False
        del node.undeclared[field]
        return True

    def delete_entity(self: Self, node_id: str) -> bool:
        """Delete an entity and all its children recursively.

        Args:
            node_id: ID of the node to delete.

        Returns:
            True if deleted, False if not found.
        """
        node = self._instances.get(node_id)
        if not node:
            return False

        def remove_recursively(n: EntityNode) -> None:
            for child in n.children:
                remove_recursively(child)
            # Remove from index
            if n.instance and hasattr(n.instance, "model_dump"):
                data = n.instance.model_dump()
                for id_field in self._get_identifier_fields(n.entity_type):
                    id_value = data.get(id_field)
                    if id_value:
                        self._unindex_identifier(n.entity_type, str(id_value), n.id)
            self._instances.pop(n.id, None)

        # Remove from parent's children list
        if node.parent_id and node.parent_id in self._instances:
            parent = self._instances[node.parent_id]
            self._remove_reference_from_parent(parent, node)
            unlink_child(parent, node)

        remove_recursively(node)
        return True

    def name_in_parent(self: Self, node_id: str) -> str | None:
        """Write the child's identifier into the parent field that holds it.

        A create places the child under its parent but leaves the parent's
        data alone; a caller that wants the parent to name its children (the
        MCP entity service does) asks for it here. The field is the one the
        child was created into, else the parent's single field for its type
        (ADR 006). The child's identifier, or its node id where it has none, is
        written as ``engine.linking`` decides: an exactly-one field keeps its
        first child, a list gains the child once (ADR 005).

        Args:
            node_id: ID of the child node.

        Returns:
            The parent field that names the child, or None when the node has
            no parent or the parent has no field for its type.

        Raises:
            KeyError: If no node has ``node_id``.
            ParentFieldChoiceError: If several parent fields hold the type and
                the child recorded none.
        """
        from metaseed.engine.linking import (
            NO_CHANGE,
            choose_parent_field,
            linked_reference_value,
        )

        child = self._instances[node_id]
        parent = self._instances.get(child.parent_id) if child.parent_id else None
        if parent is None or parent.instance is None:
            return None
        helper = self._get_helper(parent.entity_type)
        target_field = choose_parent_field(
            helper, child.entity_type, child.parent_field
        )
        if target_field is None:
            return None

        child_helper = self._get_helper(child.entity_type)
        child_data = instance_data(child.instance)
        identifier = (
            child_data.get(child_helper.identifier_field)
            if child_helper.identifier_field
            else None
        )
        child_ref = str(identifier) if identifier else child.id

        new_value = linked_reference_value(
            helper,
            target_field,
            getattr(parent.instance, target_field, None),
            child_ref,
        )
        if new_value is not NO_CHANGE:
            parent.instance = parent.instance.model_copy(
                update={target_field: new_value}
            )
        return target_field

    def _remove_reference_from_parent(
        self: Self, parent: EntityNode, child: EntityNode
    ) -> None:
        """Take the deleted child's identifier out of the parent's data.

        ``name_in_parent`` writes that identifier into the parent's reference
        field; a plain create does not, so on many datasets there is nothing
        to remove and the decision below reports ``NO_CHANGE``. Where the reference does exist, leaving it after a
        delete hands every save and export a pointer to a record that no
        longer exists. The instance is immutable-by-convention, so the cleaned
        value goes in via ``model_copy``.

        Only identifiers are matched. A parent field holding a whole embedded
        child is a duplicate record rather than a reference, and the loader no
        longer produces one — see ``DocumentLoader._split_embedded``.
        """
        from metaseed.engine.linking import NO_CHANGE, unlinked_reference_value

        if parent.instance is None or child.instance is None:
            return
        try:
            helper = self._get_helper(parent.entity_type)
        except (KeyError, AttributeError):
            return

        target_field = child.parent_field
        if target_field is None:
            return

        child_data = child.instance.model_dump()
        child_refs = {
            str(v)
            for f in self._get_identifier_fields(child.entity_type)
            if (v := child_data.get(f))
        } or {child.id}

        # The decision is engine.linking's (ADR 005); this applier lands it
        # via model_copy, since the instance is immutable-by-convention.
        new_value = unlinked_reference_value(
            helper,
            target_field,
            getattr(parent.instance, target_field, None),
            child_refs,
        )
        if new_value is not NO_CHANGE:
            parent.instance = parent.instance.model_copy(
                update={target_field: new_value}
            )

    def get_children(self: Self, node_id: str) -> list[EntityNode]:
        """Get all direct children of a node.

        Args:
            node_id: ID of the parent node.

        Returns:
            List of child EntityNodes.
        """
        node = self._instances.get(node_id)
        if node:
            return node.children
        return []

    def get_roots(self: Self) -> list[EntityNode]:
        """Get all root nodes (nodes without parents).

        Returns:
            List of root EntityNodes.
        """
        return [n for n in self._instances.values() if n.parent_id is None]

    def to_dict(self: Self) -> list[dict[str, Any]]:
        """Export all entities for serialization.

        Returns a flat list of entity data with metadata for reconstruction.
        Uses _parent_unique_id for parent references (stable across reloads).

        Returns:
            List of entity dictionaries with _type and optional _parent_unique_id.
        """
        entities: list[dict[str, Any]] = []
        carriers = self._identifier_carriers()

        def serialize_node(
            node: EntityNode,
            parent_unique_id: str | None = None,
            parent_node_id: str | None = None,
        ) -> None:
            if node.instance and hasattr(node.instance, "model_dump"):
                data = node.instance.model_dump(mode="json", exclude_none=True)
            else:
                data = {}

            for name, value in node.undeclared.items():
                data.setdefault(name, value)
            data["_type"] = node.entity_type
            # Persist the node id so it survives a reload verbatim. The graph
            # endpoint reloads the dataset from disk on every poll; without a
            # stored id, entities without an identifier value would be assigned
            # a fresh id each reload and re-appear in the graph on every tick.
            data["_node_id"] = node.id
            if parent_unique_id:
                # Parent links resolve by identifier, which survives a reload
                # and is readable in a hand-written payload.
                data["_parent_unique_id"] = parent_unique_id
            elif parent_node_id:
                # When the parent's identifier value does not name it alone:
                # it has none (routine for the drafts the UI persists), or
                # another entity of its type carries it too (#740).
                data["_parent_id"] = parent_node_id
            if node.parent_field:
                data["_parent_field"] = node.parent_field
            entities.append(data)

            # The value children name this node by: its identifier (#738).
            try:
                helper = self._get_helper(node.entity_type)
            except (KeyError, AttributeError):
                helper = None
            node_unique_id = reference_value(helper, data)
            if carriers.get((node.entity_type, node_unique_id), 0) > 1:
                node_unique_id = None

            for child in node.children:
                serialize_node(child, node_unique_id, node.id)

        for root in self.get_roots():
            serialize_node(root)

        return entities

    def _identifier_carriers(self: Self) -> dict[tuple[str, str | None], int]:
        """How many entities of each type carry each identifier value.

        Counted over every identifier field, the ones a reload resolves a
        parent reference against: a value two entities of a type carry names
        neither of them (#740).
        """
        carriers: dict[tuple[str, str | None], int] = {}
        for node in self._instances.values():
            data = instance_data(node.instance)
            values = {
                str(data[field])
                for field in self._get_identifier_fields(node.entity_type)
                if data.get(field) not in (None, "")
            }
            for value in values:
                key = (node.entity_type, value)
                carriers[key] = carriers.get(key, 0) + 1
        return carriers

    def clear(self: Self) -> None:
        """Clear all stored entity instances."""
        self._instances.clear()
        self._index.clear()
        self._typed_index.clear()
