"""Entity storage and management.

This module provides the EntityStore class for CRUD operations on entity
instances, relationship resolution, and serialization.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Self
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from metaseed.engine.linking import link_child, unlink_child
from metaseed.engine.node import IDENTIFIER_FIELDS, EntityNode

logger = logging.getLogger(__name__)


def _generate_node_id() -> str:
    """Generate a unique node ID.

    Returns:
        8-character hex string ID.
    """
    return uuid4().hex[:8]


if TYPE_CHECKING:
    from metaseed.engine.helper import EntityHelper

__all__ = ["EntityStore"]


class EntityStore:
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
            ValueError: If ``parent_field`` is ambiguous or does not hold the type.

        Example:
            >>> store.add_entity("Study", {"alias": "s1", "title": "My Study"})
            >>> store.add_entity("Sample", {"alias": "sam1", "study_ref": "s1", ...})
            >>> # Sample is auto-linked to Study via study_ref
        """
        # When created under an explicit parent, fill the child's parent-reference
        # field (e.g. investigation_id) from the parent so the caller need not
        # repeat it -- otherwise a required reference fails validation below.
        # Decide the parent field before anything is stored: an ambiguous or
        # wrong field must not leave a half-linked node behind (ADR 006).
        chosen_field = (
            self._choose_parent_field(parent_id, entity_type, parent_field)
            if parent_id is not None
            else None
        )
        if parent_id is not None:
            data = self._fill_parent_reference(entity_type, data, parent_id)

        instance = self._create_instance(entity_type, data, skip_validation)

        # Resolve parent: explicit parent_id takes precedence, then reference fields
        resolved_parent_id = parent_id
        if resolved_parent_id is None:
            resolved_parent_id = self._resolve_parent(entity_type, data)

        node = EntityNode(
            id=node_id or _generate_node_id(),
            entity_type=entity_type,
            instance=instance,
            parent_id=resolved_parent_id,
        )

        self._instances[node.id] = node

        # Link to parent's children list if parent exists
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
        """The field of ``parent_id`` a new ``child_type`` goes into (ADR 006)."""
        from metaseed.engine.linking import choose_parent_field

        parent = self._instances.get(parent_id)
        if parent is None:
            return None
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

    def _resolve_parent(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
    ) -> str | None:
        """Find parent node via reference fields.

        Examines the entity's reference fields (e.g., study_ref, sample_ref)
        and looks up the referenced entity in the index.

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

    def _fill_parent_reference(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        parent_id: str,
    ) -> dict[str, Any]:
        """Populate a child's parent-reference field from its explicit parent.

        The inverse of :meth:`_resolve_parent`: when a child is created under an
        explicit ``parent_id``, set its reference to the parent (e.g. a Study's
        ``investigation_id``, or an ENA Sample's ``study_ref``) so callers need
        not repeat it. The field name and the parent value to copy both come from
        the helper's parsed ``reference_fields`` map
        (``{field_name: (target_entity_type, target_field)}``) -- matching the
        parent's entity type -- rather than a name convention, so it works for any
        reference field regardless of naming (``_id``, ``_ref``, etc.).
        Conservative: fills only a reference field the caller left unset, and only
        when the parent actually carries the referenced value; never overrides
        provided data.

        Args:
            entity_type: Type of the child being created.
            data: The child's field values.
            parent_id: The explicit parent node id.

        Returns:
            ``data`` (a copy with the reference filled, or unchanged).
        """
        parent_node = self._instances.get(parent_id)
        if parent_node is None:
            return data
        try:
            helper = self._get_helper(entity_type)
        except (KeyError, AttributeError):
            return data

        for ref_field, (
            target_entity_type,
            target_field,
        ) in helper.reference_fields.items():
            if target_entity_type != parent_node.entity_type or data.get(ref_field):
                continue
            parent_value = getattr(parent_node.instance, target_field, None)
            if parent_value is not None:
                return {**data, ref_field: parent_value}

        return data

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

    def _remove_reference_from_parent(
        self: Self, parent: EntityNode, child: EntityNode
    ) -> None:
        """Take the deleted child's identifier out of the parent's data.

        The repositories write that identifier into the parent's reference
        field when the child is created; this store does not, so on many
        profiles there is nothing to remove and the decision below reports
        ``NO_CHANGE``. Where the reference does exist, leaving it after a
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
                # Only when the parent has no identifier VALUE — routine for
                # the drafts the UI persists. Without this the child had no
                # parent reference at all and was orphaned on reload.
                data["_parent_id"] = parent_node_id
            if node.parent_field:
                data["_parent_field"] = node.parent_field
            entities.append(data)

            # The identifier value children reference. Consult the entity's own
            # declared identifier field: hardcoding unique_id and alias produced
            # no parent link at all for the seven profiles keyed on anything
            # else, so their hierarchy flattened on every reload.
            node_unique_id = data.get("unique_id") or data.get("alias")
            if not node_unique_id:
                try:
                    id_field = self._get_helper(node.entity_type).identifier_field
                except (KeyError, AttributeError):
                    id_field = None
                if id_field:
                    candidate = data.get(id_field)
                    # Only a scalar can serve as a reference value: an
                    # identifier field may itself be entity-typed (e.g. isa
                    # ProtocolParameter.parameter_name), and a dict is neither
                    # hashable nor meaningful as a parent reference.
                    if isinstance(candidate, (str, int, float, bool)):
                        node_unique_id = str(candidate)

            for child in node.children:
                serialize_node(child, node_unique_id, node.id)

        for root in self.get_roots():
            serialize_node(root)

        return entities

    def load_from_dict(self: Self, entities: list[dict[str, Any]]) -> int:
        """Load entities from serialized data.

        Reconstructs the entity graph from a flat list of entity dictionaries.
        Handles parent relationships via _parent_id, _parent_unique_id, and
        reference fields.

        Args:
            entities: List of entity dictionaries with _type metadata.

        Returns:
            Number of entities loaded.
        """
        self.clear()

        # identifier value -> every node carrying it; linking chooses by type
        id_to_node: dict[str, list[EntityNode]] = {}
        old_id_to_node: dict[str, EntityNode] = {}
        nodes_with_parent: list[tuple[EntityNode, str, bool]] = []

        # Phase 1: Create all nodes
        for entity_data in entities:
            result = self._create_node_from_dict(entity_data)
            if result:
                node, id_to_node_entry, old_id_entry, parent_entry = result
                if id_to_node_entry:
                    id_to_node.setdefault(id_to_node_entry, []).append(node)
                if old_id_entry:
                    old_id_to_node[old_id_entry] = node
                if parent_entry:
                    nodes_with_parent.append(parent_entry)

        # Phase 2: Link nodes to parents
        self._link_by_stored_refs(nodes_with_parent, id_to_node, old_id_to_node)
        self._link_by_nested_arrays(id_to_node)
        self._link_by_reference_fields(id_to_node)

        if entities and not self._instances:
            # Every entity was skipped. Returning 0 quietly is how a whole
            # dataset went missing unnoticed: this format needs a ``_type`` on
            # each entity, and a document written by hand has none (#246).
            logger.warning(
                "Loaded 0 of %d entities: none carried a '_type'. A dataset "
                "written as a nested document loads with load_yaml or "
                "load_nested, not with load_from_dict.",
                len(entities),
            )

        return len(self._instances)

    def _create_node_from_dict(
        self: Self, entity_data: dict[str, Any]
    ) -> (
        tuple[EntityNode, str | None, str | None, tuple[EntityNode, str, bool] | None]
        | None
    ):
        """Create a single node from serialized data.

        Malformed entities (those raising ValidationError, ValueError, or
        TypeError during instance creation) are skipped and logged at warning
        level rather than aborting the load. This keeps ``load_from_dict``
        resilient while making dropped entities visible.

        Args:
            entity_data: Serialized entity dictionary with ``_type`` metadata.

        Returns:
            Tuple of (node, id_for_index, old_node_id, parent_tuple), or None
            if the entity has no type, an unknown type, or is malformed.
        """
        entity_type = entity_data.get("_type")
        if not entity_type:
            return None

        try:
            helper = self._get_helper(entity_type)
        except (KeyError, AttributeError):
            return None

        try:
            parent_unique_id = entity_data.get("_parent_unique_id")
            old_parent_id = entity_data.get("_parent_id")
            old_node_id = entity_data.get("_node_id")

            # The model takes the declared fields; a value under any other
            # name is kept beside it, or the next save loses it.
            valid_fields = set(helper.all_fields)
            fields = {
                k: v
                for k, v in entity_data.items()
                if not k.startswith("_") and k in valid_fields
            }
            undeclared = {
                k: v
                for k, v in entity_data.items()
                if not k.startswith("_") and k not in valid_fields
            }

            try:
                instance = self._create_instance(entity_type, fields)
            except ValidationError as exc:
                # Kept, whatever validation refused. The UI persists drafts on
                # purpose (a root can be saved before its required children
                # exist), and an importer stores what a server sent (a BrAPI
                # entry type in capitals, a facility term outside the
                # vocabulary); dropping either on read lost the entity and
                # orphaned its children, because several routes reload from
                # disk on ordinary navigation, and only a log line said so.
                # ``validate()`` reports what is wrong with it.
                logger.warning(
                    "%s %s has values validation refuses (%s); kept, and "
                    "Validate reports them.",
                    entity_type,
                    entity_data.get("_node_id")
                    or fields.get(helper.identifier_field or "", ""),
                    "; ".join(
                        f"{'.'.join(str(p) for p in err.get('loc', ()))}: {err.get('msg')}"
                        for err in exc.errors()[:3]
                    ),
                )
                instance = self._create_instance(
                    entity_type, fields, skip_validation=True
                )

            # Restore the persisted node id so a node keeps the same identity
            # across reloads (the graph endpoint reloads from disk on every
            # poll). Fall back to the identifier value for datasets written
            # before ids were persisted, and only generate one as a last resort
            # for entities that have neither. Never reuse an id already in use:
            # entities that collide on the same value must stay distinct nodes
            # rather than overwriting each other and silently disappearing.
            # The repeat takes a suffix counting it, not a random id: it
            # depends only on the file's order, so it is the same on every
            # load, and the graph does not redraw the node on every poll.
            id_field = helper.identifier_field
            entity_id = fields.get(id_field) if id_field else None
            base_id = old_node_id or (
                str(entity_id) if entity_id else _generate_node_id()
            )
            node_id = base_id
            repeat = 1
            while node_id in self._instances:
                repeat += 1
                node_id = f"{base_id}-{repeat}"

            node = EntityNode(
                id=node_id,
                entity_type=entity_type,
                instance=instance,
                parent_id=None,
                parent_field=entity_data.get("_parent_field"),
                undeclared=undeclared,
            )
            self._instances[node.id] = node

            # Build return values
            id_for_index = str(entity_id) if entity_id else None
            # Index by every identifier field, matching add_entity, so that
            # references resolve after a reload regardless of which id field
            # they target.
            for id_field in self._get_identifier_fields(entity_type):
                id_value = fields.get(id_field)
                if id_value:
                    self._index_identifier(entity_type, str(id_value), node.id)

            parent_entry = None
            if parent_unique_id:
                parent_entry = (node, parent_unique_id, True)
            elif old_parent_id:
                parent_entry = (node, old_parent_id, False)

            return (node, id_for_index, old_node_id, parent_entry)

        except (ValidationError, ValueError, TypeError) as exc:
            identifier = entity_data.get("_node_id")
            if identifier is None:
                for id_field in IDENTIFIER_FIELDS:
                    if entity_data.get(id_field) is not None:
                        identifier = entity_data[id_field]
                        break
                else:
                    identifier = "<unknown>"
            logger.warning(
                "Skipping malformed entity of type %r (identifier=%r): %s",
                entity_type,
                identifier,
                exc,
            )
            return None

    def _container_of(
        self: Self, child: EntityNode, candidates: list[EntityNode]
    ) -> EntityNode | None:
        """The candidate whose type can hold ``child``, else the last one indexed.

        A stored parent reference is an identifier value, and a value can
        belong to records of several types (ADR 006). When the child states the
        field that holds it, the candidate whose type has that field for the
        child's type is taken first: an investigation and a study can share an
        identifier, and only ``contacts`` or ``persons`` says which holds a
        person.
        """
        if child.parent_field:
            for candidate in candidates:
                try:
                    helper = self._get_helper(candidate.entity_type)
                except (KeyError, AttributeError):
                    continue
                if helper.child_fields.get(child.parent_field) == child.entity_type:
                    return candidate
        for candidate in candidates:
            try:
                helper = self._get_helper(candidate.entity_type)
            except (KeyError, AttributeError):
                continue
            if child.entity_type in helper.child_fields.values():
                return candidate
        return candidates[-1] if candidates else None

    @staticmethod
    def _of_type(
        candidates: list[EntityNode], entity_type: str | None
    ) -> EntityNode | None:
        """The candidate of ``entity_type``; any candidate when no type is known."""
        if entity_type is None:
            return candidates[-1] if candidates else None
        for candidate in candidates:
            if candidate.entity_type == entity_type:
                return candidate
        return None

    def _link_by_stored_refs(
        self: Self,
        nodes_with_parent: list[tuple[EntityNode, str, bool]],
        id_to_node: dict[str, list[EntityNode]],
        old_id_to_node: dict[str, EntityNode],
    ) -> None:
        """Link nodes to parents by stored _parent_unique_id or _parent_id."""
        for node, parent_ref, is_unique_id in nodes_with_parent:
            parent_node = (
                self._container_of(node, id_to_node.get(parent_ref, []))
                if is_unique_id
                else old_id_to_node.get(parent_ref)
            )
            if parent_node:
                link_child(parent_node, node)
                self._recover_parent_field(parent_node, node)

    def _link_by_nested_arrays(
        self: Self, id_to_node: dict[str, list[EntityNode]]
    ) -> None:
        """Link children via parent's nested array fields.

        Every node is examined as a potential PARENT here — a mid-level node
        that has itself been parented still owns children, so there is no
        parent_id short-circuit (the child-side ``parent_id is None`` check
        below already prevents re-linking). The same guard IS correct in
        ``_link_by_reference_fields``, where the iterated node is the child.
        """
        for node in list(self._instances.values()):
            try:
                helper = self._get_helper(node.entity_type)
            except (KeyError, AttributeError):
                continue

            node_data = node.instance.model_dump() if node.instance else {}

            nested = helper.nested_fields
            for field_name in nested:
                value = node_data.get(field_name)
                if value in (None, "", [], {}):
                    continue
                # `linking.linked_reference_value` writes a SCALAR for a
                # `type: entity` field and a list otherwise. Reading only lists
                # meant an owned single-entity field was never linked here, and
                # `_link_by_reference_fields` then linked it the other way
                # round — the owned child became the parent.
                child_ids = value if isinstance(value, list) else [value]

                for child_id in child_ids:
                    child_node = self._of_type(
                        id_to_node.get(str(child_id), []), nested[field_name]
                    )
                    if child_node and child_node.parent_id is None:
                        link_child(node, child_node, field_name)

    def _link_by_reference_fields(
        self: Self, id_to_node: dict[str, list[EntityNode]]
    ) -> None:
        """Link orphan nodes to parents via reference fields.

        A reference field does not merely record a link here: it decides the
        parent. That is what makes a self-referencing type — Darwin Core's
        ``parentEventID`` naming another Event, ``acceptedNameUsageID`` naming
        another Taxon — able to build a hierarchy at all, and also what makes a
        cycle dangerous. Two records naming each other would each become the
        other's parent, leaving a dataset with no roots (every node has a
        parent) and a ``children`` graph that recurses without end.

        A node is therefore never parented under one of its own descendants.
        """
        for node in list(self._instances.values()):
            if node.parent_id:
                continue

            try:
                helper = self._get_helper(node.entity_type)
            except (KeyError, AttributeError):
                continue

            node_data = node.instance.model_dump() if node.instance else {}

            references = helper.reference_fields
            for field_name in references:
                ref_value = node_data.get(field_name)
                if not ref_value:
                    continue

                target = (
                    references[field_name] if isinstance(references, dict) else None
                )
                parent_node = self._of_type(
                    id_to_node.get(str(ref_value), []),
                    target[0] if target else None,
                )
                if parent_node is None or parent_node.id == node.id:
                    continue
                if self._would_cycle(node, parent_node):
                    logger.warning(
                        "%s '%s' references '%s', which is already beneath it; "
                        "leaving it unparented rather than closing a cycle.",
                        node.entity_type,
                        node.id,
                        ref_value,
                    )
                    continue
                link_child(parent_node, node)
                self._recover_parent_field(parent_node, node)
                break

    def _would_cycle(self: Self, node: EntityNode, parent: EntityNode) -> bool:
        """Whether parenting ``node`` under ``parent`` closes a loop.

        True when ``parent`` is ``node`` itself or sits beneath it already.
        Walked upwards from the proposed parent, which is bounded by the number
        of nodes even if the graph is already inconsistent.
        """
        seen: set[str] = set()
        current: EntityNode | None = parent
        while current is not None:
            if current.id == node.id:
                return True
            if current.id in seen:
                # The existing graph is already looped; refuse to add to it.
                return True
            seen.add(current.id)
            current = (
                self._instances.get(current.parent_id) if current.parent_id else None
            )
        return False

    def clear(self: Self) -> None:
        """Clear all stored entity instances."""
        self._instances.clear()
        self._index.clear()
        self._typed_index.clear()
