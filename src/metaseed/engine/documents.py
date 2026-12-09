"""Reading a dataset as a person writes it.

A dataset arrives in one of two shapes. The store's own serialization is a flat
list where every entity carries a ``_type`` and a reference to its parent; a
document is a root object with its children embedded in its own fields, which is
how the shipped examples, the exporter's YAML and anything hand-written are
written.

Only the first was ever read. A document was handed to the same loader, which
skipped every entity for want of a ``_type`` and returned zero — silently, which
is why nobody noticed the shipped examples could not be loaded by a consumer
(#246).

This lives apart from :class:`~metaseed.engine.entity_graph.EntityGraph` because it is
one job with one dependency — somewhere to put entities — and the graph had
grown to thirty-odd methods that change for unrelated reasons.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from pydantic import ValidationError

if TYPE_CHECKING:
    from pathlib import Path

    from metaseed.engine.helper import EntityHelper
    from metaseed.engine.node import EntityNode


class EntitySink(Protocol):
    """Somewhere to put an entity, and enough to know what may nest in it.

    A protocol rather than the facade itself: this loader needs three things,
    and stating them is cheaper than depending on a class with thirty-eight
    methods. It also means a test can hand it a list.
    """

    def add_entity(
        self,
        entity_type: str,
        data: dict[str, Any],
        node_id: str | None = ...,
        parent_id: str | None = ...,
        skip_validation: bool = ...,
        parent_field: str | None = ...,
    ) -> EntityNode:
        """Store one entity, optionally under a parent in a named field."""
        ...

    def get_helper(self, entity_type: str) -> EntityHelper | None:
        """The helper for a type, or ``None`` when the profile has no such type."""
        ...

    def uses_ownership(self) -> bool:
        """Whether the profile declares containment with ``owns`` markers."""
        ...


def is_serialized(entities: list[Any]) -> bool:
    """Whether this is the store's own serialization rather than a document.

    The serialized form carries a ``_type`` on every entity; a document written
    by a person carries none. Deciding by what is present beats deciding by
    shape: a single entity is a mapping either way.
    """
    return any(isinstance(e, dict) and "_type" in e for e in entities)


def _add_coercing(
    sink: EntitySink,
    entity_type: str,
    data: dict[str, Any],
    parent_id: str | None = None,
    parent_field: str | None = None,
) -> EntityNode:
    """Store one entity, applying the profile's declared types where it can.

    A nested document carries whatever its serialization could express: YAML
    quotes a date, and a workbook writes every cell as text on purpose, so a
    field the profile declares a date or an integer arrives as a string. Storing
    it unvalidated kept that string in the typed field. Nothing failed, because
    pydantic serializes it anyway and only warns -- it surfaced later, at export,
    where a string in a date field is rejected by the receiving schema.

    Validation is attempted first, so a well-formed entity gains the coercion the
    profile already describes. Anything pydantic rejects falls back to the
    unvalidated path this loader has always used: a document may hold an
    incomplete entity, which the UI persists on purpose, and a value a person
    typed that is not the declared type is still their input. Neither may cost
    them the record, and ``validate()`` continues to report both.
    """
    try:
        return sink.add_entity(
            entity_type,
            data,
            parent_id=parent_id,
            skip_validation=False,
            parent_field=parent_field,
        )
    except ValidationError:
        return sink.add_entity(
            entity_type,
            data,
            parent_id=parent_id,
            skip_validation=True,
            parent_field=parent_field,
        )


class DocumentLoader:
    """Loads a nested document into an :class:`EntitySink`.

    Attributes:
        sink: Where loaded entities are put.
        default_root: The entity type a document is assumed to be when the
            caller does not say.
    """

    def __init__(self, sink: EntitySink, default_root: str | None = None) -> None:
        """Initialize the loader.

        Args:
            sink: Where to put the entities.
            default_root: The profile's root entity, used when a document does
                not say what it is.
        """
        self.sink = sink
        self.default_root = default_root

    def load(self, document: dict[str, Any], entity_type: str | None = None) -> int:
        """Load one entity and the entities nested inside it.

        Where the profile declares containment with ``owns`` markers, only the
        owned fields are walked, so an embedded value-object — an
        ``OntologyAnnotation`` in ``Assay.measurement_type``, a ``Comment`` —
        stays inline instead of becoming a separate node that nothing links to.
        Profiles without markers treat every nested field as containment.

        Args:
            document: The root entity's data, with children embedded.
            entity_type: What the root is. Defaults to the profile's root.

        Returns:
            Number of entities loaded, the root included.
        """
        root_type = entity_type or self.default_root
        if root_type is None:
            return 0
        stored, embedded = self._split_embedded(document, root_type)
        node = _add_coercing(self.sink, root_type, stored)
        return 1 + self._load_children(embedded, node.id)

    def embedded_children(
        self, data: dict[str, Any], entity_type: str
    ) -> list[tuple[str, dict[str, Any], str]]:
        """The child entities an entity's data holds written inside it.

        Args:
            data: The entity's field values.
            entity_type: What the entity is.

        Returns:
            One ``(child type, child data, field)`` per embedded child, as
            :meth:`load_children` takes them.
        """
        return self._split_embedded(data, entity_type)[1]

    def load_children(
        self, embedded: list[tuple[str, dict[str, Any], str]], parent_id: str
    ) -> int:
        """Add embedded children under an entity that is already loaded.

        Args:
            embedded: ``(child type, child data, field)`` triples, as
                :meth:`embedded_children` returns them.
            parent_id: The node they belong under.

        Returns:
            Number of entities loaded, nested ones included.
        """
        return self._load_children(embedded, parent_id)

    def _split_embedded(
        self, data: dict[str, Any], entity_type: str
    ) -> tuple[dict[str, Any], list[tuple[str, dict[str, Any], str]]]:
        """Separate an entity's own data from the children embedded in it.

        A child that is materialised as its own node must not also remain
        inside its parent: the store would hold the record twice, every export
        would emit it twice, and deleting the node would leave the parent's
        copy behind. The link is carried by the child's parent-reference field,
        which ``add_entity`` fills, so the embedded object is a duplicate and
        not a second link.

        A plain string in the same field NAMES a child rather than embedding
        one. That is a reference, and it is kept.

        Returns:
            The data to store for this entity, and the (child type, data,
            field) triples to load beneath it. The field is recorded on the
            child, so a parent holding one type in several fields keeps each
            child where the document put it (ADR 006).
        """
        helper = self.sink.get_helper(entity_type)
        if helper is None:
            return data, []

        child_fields = (
            helper.owned_child_fields
            if self.sink.uses_ownership()
            else helper.nested_fields
        )

        stored = dict(data)
        embedded: list[tuple[str, dict[str, Any], str]] = []
        for field_name, child_type in child_fields.items():
            raw = data.get(field_name)
            items = [raw] if isinstance(raw, dict) else raw
            if not isinstance(items, list):
                continue
            if self.sink.get_helper(child_type) is None:
                continue

            objects = [item for item in items if isinstance(item, dict)]
            if not objects:
                continue
            embedded.extend((child_type, item, field_name) for item in objects)

            named = [item for item in items if not isinstance(item, dict)]
            if isinstance(raw, dict):
                # An exactly-one-child field held that child; it has no list
                # shape to preserve, so the field goes rather than emptying.
                stored.pop(field_name, None)
            else:
                stored[field_name] = named

        return stored, embedded

    def _load_children(
        self, embedded: list[tuple[str, dict[str, Any], str]], parent_id: str
    ) -> int:
        """Add each embedded child under ``parent_id``, recursively."""
        loaded = 0
        for child_type, item, field_name in embedded:
            stored, nested = self._split_embedded(item, child_type)
            child = _add_coercing(
                self.sink,
                child_type,
                stored,
                parent_id=parent_id,
                parent_field=field_name,
            )
            loaded += 1 + self._load_children(nested, child.id)
        return loaded


def read_yaml(path: str | Path) -> Any:
    """The parsed contents of a YAML file.

    Separated from the loading so the format decision below can be tested
    without a file, and so a caller holding parsed data need not write it to
    disk first.
    """
    from pathlib import Path as _Path

    import yaml

    with _Path(path).open() as f:
        return yaml.safe_load(f)
