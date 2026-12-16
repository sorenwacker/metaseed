"""Reading a dataset stored in the flat format into an :class:`EntityStore`.

The flat format is a list of entity dictionaries, each with ``_type`` and the
``_parent_*`` keys that place it. Reading it creates every node, then links
them by the stored parent references, the parents' nested fields and the
reference fields, in that order. An entity that cannot be placed is passed to
the caller's sink with the reason, or logged when there is none (#513).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Self
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from metaseed.engine.linking import link_child
from metaseed.engine.node import IDENTIFIER_FIELDS, EntityNode

if TYPE_CHECKING:
    from metaseed.engine.helper import EntityHelper

logger = logging.getLogger(__name__)

__all__ = ["FlatFormatReader", "UnplacedSink", "generate_node_id"]

#: Receives a stored entity a flat load could not place and the reason (#513).
UnplacedSink = Callable[[dict[str, Any], str], None]


def _log_unplaced(entity: dict[str, Any], reason: str) -> None:
    """The sink of a load whose caller passed none: the drop is logged."""
    identifier = entity.get("_node_id")
    if identifier is None:
        identifier = next(
            (entity[f] for f in IDENTIFIER_FIELDS if entity.get(f) is not None),
            "<unknown>",
        )
    logger.warning(
        "Skipping stored entity of type %r (identifier=%r): %s",
        entity.get("_type"),
        identifier,
        reason,
    )


def generate_node_id() -> str:
    """Generate a unique node ID.

    Returns:
        8-character hex string ID.
    """
    return uuid4().hex[:8]


def reference_value(helper: Any, data: dict[str, Any]) -> str | None:
    """The value a saved child names its parent by: the parent's identifier.

    The value of the declared identifier field (``helper.identifier_field``),
    when it is a scalar: an identifier field may itself be entity-typed (isa
    ``ProtocolParameter.parameter_name``), and a dict is no reference. The
    writer once preferred ``unique_id`` and ``alias``, which the reader did
    not index when another field was the identifier, so the children of such
    an entity became roots on every reload (#738).

    Args:
        helper: The parent type's helper, or ``None`` when unknown.
        data: The parent's field values.

    Returns:
        The value, or ``None`` when the parent has none (a draft).
    """
    field = getattr(helper, "identifier_field", None)
    value = data.get(field) if field else None
    if isinstance(value, (str, int, float, bool)) and value != "":
        return str(value)
    return None


class FlatFormatReader:
    """The flat-format reader :class:`EntityStore` inherits.

    It holds no state of its own: it reads into the store's nodes and indexes,
    through the store's own creation and indexing methods.
    """

    _instances: dict[str, EntityNode]
    _get_helper: Callable[[str], EntityHelper]

    if TYPE_CHECKING:

        def clear(self: Self) -> None: ...

        def _create_instance(
            self: Self,
            entity_type: str,
            data: dict[str, Any],
            skip_validation: bool = False,
        ) -> BaseModel: ...

        def _index_identifier(
            self: Self, entity_type: str, value: str, node_id: str
        ) -> None: ...

        def _get_identifier_fields(self: Self, entity_type: str) -> list[str]: ...

        def _recover_parent_field(
            self: Self, parent: EntityNode, child: EntityNode
        ) -> None: ...

    def load_from_dict(
        self: Self,
        entities: list[dict[str, Any]],
        on_skip: UnplacedSink | None = None,
    ) -> int:
        """Load entities from serialized data.

        Reconstructs the entity graph from a flat list of entity dictionaries.
        Handles parent relationships via _parent_id, _parent_unique_id, and
        reference fields.

        Args:
            entities: List of entity dictionaries with _type metadata.
            on_skip: Called with each entity that cannot be placed and why
                (#513); without it the drop is only logged.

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
            result = self._create_node_from_dict(entity_data, on_skip or _log_unplaced)
            if result:
                node, ids_for_index, old_id_entry, parent_entry = result
                for value in ids_for_index:
                    id_to_node.setdefault(value, []).append(node)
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
        self: Self, entity_data: dict[str, Any], on_skip: UnplacedSink
    ) -> (
        tuple[EntityNode, list[str], str | None, tuple[EntityNode, str, bool] | None]
        | None
    ):
        """Create a single node from serialized data.

        An entity with no type, a type the profile lacks, or values its model
        cannot be built from (ValueError or TypeError) is passed to ``on_skip``
        with the reason instead of aborting the load; a ValidationError alone
        keeps the entity, unvalidated.

        Args:
            entity_data: Serialized entity dictionary with ``_type`` metadata.
            on_skip: Receives an entity that cannot be placed and why.

        Returns:
            Tuple of (node, ids_for_index, old_node_id, parent_tuple), or None
            if the entity has no type, an unknown type, or is malformed.
        """
        entity_type = entity_data.get("_type")
        if not entity_type:
            on_skip(entity_data, "it has no '_type'")
            return None

        try:
            helper = self._get_helper(entity_type)
        except (KeyError, AttributeError):
            on_skip(entity_data, f"the profile defines no entity '{entity_type}'")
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
                str(entity_id) if entity_id else generate_node_id()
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

            # Index by every identifier field, matching add_entity, so that
            # references -- and a stored parent reference, which an earlier
            # writer took from ``unique_id`` or ``alias`` -- resolve after a
            # reload whichever identifier field they name (#738).
            ids_for_index: list[str] = []
            for id_field in self._get_identifier_fields(entity_type):
                id_value = fields.get(id_field)
                if id_value:
                    self._index_identifier(entity_type, str(id_value), node.id)
                    if str(id_value) not in ids_for_index:
                        ids_for_index.append(str(id_value))

            parent_entry = None
            if parent_unique_id:
                parent_entry = (node, parent_unique_id, True)
            elif old_parent_id:
                parent_entry = (node, old_parent_id, False)

        except (ValidationError, ValueError, TypeError) as exc:
            on_skip(entity_data, f"it could not be created: {exc}")
            return None
        else:
            return (node, ids_for_index, old_node_id, parent_entry)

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
