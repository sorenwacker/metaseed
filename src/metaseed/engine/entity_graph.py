"""The entities of one dataset of one profile version (ADR 008).

``EntityGraph`` is the engine: it builds a model per entity type from the
profile, stores the entities, links parents, children and references, gives
tree and graph views, and reads and writes documents. ``MetaseedClient`` is
built on it; nothing above the client reaches it directly.
"""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel

from metaseed.engine.documents import DocumentLoader, is_serialized, read_yaml
from metaseed.engine.flat_format import UnplacedSink
from metaseed.engine.helper import EntityHelper
from metaseed.engine.node import EntityNode
from metaseed.engine.parent_links import RelinkSink, log_replaced_link
from metaseed.engine.store import EntityStore
from metaseed.engine.views import get_tree, to_graph
from metaseed.models import get_model
from metaseed.models.factory import (
    create_model_from_spec,
    register_model,
    set_model_context,
)
from metaseed.specs.loader import SpecLoader, with_rule_constraints
from metaseed.specs.ordering import containment_order
from metaseed.specs.schema import ProfileSpec

__all__ = ["EntityGraph"]


class EntityGraph:
    """The entities of one dataset, built from one profile version.

    Supports dependency injection for custom loading strategies: a custom
    ``loader`` for alternative spec loading, or a pre-loaded ``spec`` that
    bypasses the loader.
    """

    def __init__(
        self: Self,
        profile: str = "miappe",
        version: str | None = None,
        *,
        loader: SpecLoader | None = None,
        spec: ProfileSpec | None = None,
    ) -> None:
        """Build the entity graph for a profile version.

        Args:
            profile: Profile name (e.g., "miappe", "isa").
            version: Profile version. If None, uses the latest available
                (or spec.version if spec is provided).
            loader: Optional custom SpecLoader instance. If not provided,
                a default loader is created. When a custom loader is provided,
                it is used for all spec loading operations.
            spec: Optional pre-loaded ProfileSpec. If provided, the loader
                is not used for entity loading. The spec.version takes
                precedence over the version parameter. Its rules' pattern,
                enum and range are copied onto their fields, in a copy of it
                (:func:`metaseed.specs.loader.with_rule_constraints`).
        """
        self._profile = profile.lower()
        # A rule's pattern, enum and range land on their field, as they do for
        # a profile the loader reads: the engine leaves them to the field (#876).
        self._spec = with_rule_constraints(spec) if spec is not None else None
        self._custom_loader = loader is not None

        # Use provided loader or create default
        self._loader = (
            loader if loader is not None else SpecLoader(profile=self._profile)
        )

        # Determine version
        if spec is not None:
            self._version = spec.version
        elif version is not None:
            self._version = version
        else:
            versions = self._loader.list_versions()
            if not versions:
                from metaseed.api.errors import ProfileNotFoundError

                raise ProfileNotFoundError(profile)
            self._version = versions[-1]

        self._entities: dict[str, EntityHelper] = {}
        self._load_entities()

        # Initialize EntityStore with helper getter and instance creator
        self._store = EntityStore(
            helper_getter=self._get_helper,
            instance_creator=self._create_instance,
        )

    def _get_helper(self: Self, entity_type: str) -> EntityHelper:
        """Get EntityHelper by entity type name.

        Args:
            entity_type: Name of the entity type.

        Returns:
            EntityHelper for the entity type.

        Raises:
            AttributeError: If entity type not found — the same exception the
                validated path raises, and the one ``add_entity`` documents.
                Raising KeyError here meant which error a caller got depended
                on ``skip_validation``.
        """
        if entity_type in self._entities:
            return self._entities[entity_type]
        raise AttributeError(
            f"Entity '{entity_type}' not found in {self._profile} "
            f"v{self.version}. Available: {', '.join(sorted(self._entities))}"
        )

    def _create_instance(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        skip_validation: bool = False,
    ) -> BaseModel:
        """Create a model instance.

        Args:
            entity_type: Name of the entity type.
            data: Field values for the entity.
            skip_validation: If True, skip Pydantic validation.

        Returns:
            Pydantic model instance.
        """
        return self._get_helper(entity_type).create(
            skip_validation=skip_validation, **data
        )

    def _store_entity(self: Self, entity_type: str, data: dict[str, Any]) -> EntityNode:
        """Store an entity (callback for EntityHelper).

        Args:
            entity_type: Name of the entity type.
            data: Field values for the entity.

        Returns:
            EntityNode for the stored entity.
        """
        return self._store.add_entity(entity_type, data)

    def _load_entities(self: Self) -> None:
        """Load all entity helpers for this profile.

        Uses the injected spec if available, otherwise falls back to the loader.
        When a spec or custom loader is injected, models are created directly
        from entity specs to avoid requiring the spec to exist on the filesystem.
        """
        if self._spec is not None:
            entity_names = self._spec.list_entities()
        else:
            entity_names = self._loader.list_entities(self._version)

        # Set model context for nested entity resolution
        set_model_context(self._profile, self._version)

        # Use direct model creation when custom loader or spec is provided.
        # This avoids get_model creating its own internal loader.
        use_direct_model_creation = self._spec is not None or self._custom_loader

        for name in entity_names:
            if self._spec is not None:
                entity_spec = self._spec.get_entity(name)
            else:
                entity_spec = self._loader.load_entity(name, self._version)

            if use_direct_model_creation:
                # Create model directly from spec to avoid filesystem lookup
                model = create_model_from_spec(entity_spec)
                register_model(entity_spec.name, model, self._profile, self._version)
            else:
                model = get_model(name, self._version, self._profile)

            self._entities[name] = EntityHelper(
                entity_name=name,
                spec=entity_spec,
                model=model,
                profile=self._profile,
                version=self._version,
                store_callback=self._store_entity,
                identifier_of=self._identifier_field_of,
            )

        # Present entities in a topologically valid order -- every container
        # before the types it contains -- so every consumer of ``entities``
        # (the Excel export's sheets, the graph legend) sees a parent before its
        # children. A profile already declared that way is unchanged; one that
        # is not (a spec saved with its root last) is corrected here at runtime.
        children_of = {
            name: list(helper.nested_fields.values())
            for name, helper in self._entities.items()
        }
        ordered = containment_order(list(self._entities), children_of)
        self._entities = {name: self._entities[name] for name in ordered}

    # ========================================================================
    # Instance Storage Methods (delegated to EntityStore)
    # ========================================================================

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
            node_id: Optional node ID. If not provided, an 8-character hex
                ID is generated.
            parent_id: Optional explicit parent node ID. If not provided,
                      attempts to resolve parent via reference fields.
            skip_validation: If True, skip Pydantic validation. Use for
                progressive editing where entities are saved with incomplete data.
            parent_field: The parent field the entity goes into. Required when
                the parent holds this entity type in several fields (ADR 006).
            on_relink: Receives each value of the entity's parent links the
                parent's replaced (#879); without it the replacement is silent.

        Returns:
            The created EntityNode.

        Raises:
            AttributeError: If entity_type is not found in this profile.

        Example:
            >>> graph = EntityGraph("ena", "1.0")
            >>> graph.add_entity("Study", {"alias": "s1", "title": "My Study"})
            >>> graph.add_entity("Sample", {"alias": "sam1", "study_ref": "s1", ...})
            >>> # Sample is auto-linked to Study via study_ref
        """
        return self._store.add_entity(
            entity_type,
            data,
            node_id,
            parent_id,
            skip_validation,
            parent_field,
            on_relink,
        )

    def parent_from_references(
        self: Self, entity_type: str, data: dict[str, Any]
    ) -> str | None:
        """The node a new ``entity_type`` with ``data`` would be placed under.

        The entity a reference field of ``data`` names (a Sample's ``study_ref``
        naming a Study), by the reference's target type and value: the lookup
        ``add_entity`` makes when no parent is given.

        Args:
            entity_type: Type of the entity to be created.
            data: Its field values.

        Returns:
            The parent's node id, or ``None`` when no reference names one.
        """
        return self._store.parent_from_references(entity_type, data)

    def get_entity(self: Self, node_id: str) -> EntityNode | None:
        """Get an entity node by its ID.

        Args:
            node_id: The node ID to look up.

        Returns:
            EntityNode if found, None otherwise.
        """
        return self._store.get_entity(node_id)

    def get_entity_by_ref(
        self: Self, ref_value: str, entity_type: str | None = None
    ) -> EntityNode | None:
        """Get an entity node by its reference value (alias/unique_id).

        Args:
            ref_value: The alias or unique_id to look up.
            entity_type: The type the record must have. An identifier value
                can belong to records of several types (ADR 006).

        Returns:
            EntityNode if found, None otherwise.
        """
        return self._store.get_entity_by_ref(ref_value, entity_type)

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
        """
        return self._store.update_entity(node_id, data, skip_validation)

    def remove_undeclared(self: Self, node_id: str, field: str) -> bool:
        """Remove a value stored under a field the profile does not define.

        Args:
            node_id: ID of the node.
            field: The undeclared field name.

        Returns:
            True if the value was removed, False if the node or value is absent.
        """
        return self._store.remove_undeclared(node_id, field)

    def delete_entity(self: Self, node_id: str) -> bool:
        """Delete an entity and all its children recursively.

        Args:
            node_id: ID of the node to delete.

        Returns:
            True if deleted, False if not found.
        """
        return self._store.delete_entity(node_id)

    def name_in_parent(self: Self, node_id: str) -> str | None:
        """Write the child's identifier into its parent's field; see the store."""
        return self._store.name_in_parent(node_id)

    def get_children(self: Self, node_id: str) -> list[EntityNode]:
        """Get all direct children of a node.

        Args:
            node_id: ID of the parent node.

        Returns:
            List of child EntityNodes.
        """
        return self._store.get_children(node_id)

    def get_roots(self: Self) -> list[EntityNode]:
        """Get all root nodes (nodes without parents).

        Returns:
            List of root EntityNodes.
        """
        return self._store.get_roots()

    def entity_label(self: Self, node: EntityNode) -> str:
        """How every surface names ``node``: its type's label field, else a fallback.

        Args:
            node: A node of this graph.

        Returns:
            The display label.
        """
        helper = self.get_helper(node.entity_type)
        if helper and node.instance:
            return helper.get_label(node.instance)
        return node.label

    def list_entities(self: Self, entity_type: str | None = None) -> list[EntityNode]:
        """List all stored entities, optionally filtered by type.

        Args:
            entity_type: Optional entity type to filter by (e.g., "Investigation").

        Returns:
            List of EntityNodes matching the filter.

        Example:
            >>> m.list_entities()  # All entities
            >>> m.list_entities("Investigation")  # Only Investigations
        """
        all_nodes = list(self._store._instances.values())
        if entity_type:
            return [n for n in all_nodes if n.entity_type == entity_type]
        return all_nodes

    def to_dict(self: Self) -> list[dict[str, Any]]:
        """Export all entities for serialization.

        Returns a flat list of entity data with metadata for reconstruction.
        Uses _parent_unique_id for parent references (stable across reloads).

        Returns:
            List of entity dictionaries with _type and optional _parent_unique_id.
        """
        return self._store.to_dict()

    def load_from_dict(
        self: Self,
        entities: list[dict[str, Any]],
        on_skip: UnplacedSink | None = None,
        on_relink: RelinkSink | None = None,
    ) -> int:
        """Load entities from serialized data.

        Reconstructs the entity graph from a flat list of entity dictionaries.
        Handles parent relationships via _parent_id, _parent_unique_id, and
        reference fields.

        A child written inside its parent's field, as a saved-dataset file
        built from a nested example holds it, becomes an entity of its own
        under that parent, unless the list also stores children of that parent
        in that field: then the embedded objects are an old copy of them and
        the records count. Left in the field, such a child was seen by no
        validation, link check or sync (#500).

        Args:
            entities: List of entity dictionaries with _type metadata.
            on_skip: Called with each entity that cannot be placed and why
                (#513); without it the drop is only logged.
            on_relink: Called with each parent link the load replaced, once
                every entity is placed (#879); without it the replacement is
                only logged.

        Returns:
            Number of entities loaded.
        """
        loaded = self._store.load_from_dict(entities, on_skip)
        added = self._load_embedded_children()
        report = on_relink or log_replaced_link
        for node in list(self._store._instances.values()):
            self._store.relink(node, report)
        return loaded + added

    def _load_embedded_children(self: Self) -> int:
        """Make entities of the children embedded in loaded records.

        Decided per parent and field. Where the parent has children stored as
        records in the field, the embedded objects are a copy written next to
        them, which may be out of date (a renamed record keeps its old name in
        the copy), so they are left as they are. Where it has none, they are
        its children; they are loaded and taken out of the field, so the next
        save writes them once.

        Returns:
            Number of entities added, nested ones included.
        """
        loader = self._document_loader()
        added = 0
        for node in list(self._store._instances.values()):
            if node.instance is None:
                continue
            data = node.instance.model_dump()
            embedded = loader.embedded_children(data, node.entity_type)
            # A stored child counts for the field it records; one recording
            # none (a file older than ``_parent_field``) may sit in any field
            # of its type, so it counts for each (#742).
            stored_in = {c.parent_field for c in node.children if c.parent_field}
            unplaced_types = {
                c.entity_type for c in node.children if not c.parent_field
            }
            new = [
                (child_type, data, field)
                for child_type, data, field in embedded
                if field not in stored_in and child_type not in unplaced_types
            ]
            if not new:
                continue
            for field in {field for _, _, field in new}:
                # Read from the dump: the instance may hold the embedded
                # objects as models, which are not dicts.
                value = data.get(field)
                kept = (
                    [item for item in value if not isinstance(item, dict)]
                    if isinstance(value, list)
                    else None
                )
                node.instance = node.instance.model_copy(update={field: kept})
            added += loader.load_children(new, node.id)
        return added

    def load_nested(
        self: Self, document: dict[str, Any], entity_type: str | None = None
    ) -> int:
        """Load one entity and the entities nested inside it.

        A dataset as a person writes it: a root object whose child entities are
        embedded in its own fields, recursively. This is the format of every
        shipped example, and of the YAML the exporter and the UI produce.

        Args:
            document: The root entity's data, with children embedded.
            entity_type: What the root is. Defaults to the profile's root
                entity.

        Returns:
            Number of entities loaded, the root included.

        Example:
            >>> graph = EntityGraph("miappe", "1.1")
            >>> graph.load_nested({"unique_id": "INV-1", "studies": [...]})
        """
        return self._document_loader().load(document, entity_type)

    def _document_loader(self: Self) -> DocumentLoader:
        """The loader for documents in this profile."""
        return DocumentLoader(self, self.root_entity())

    def root_entity(self: Self) -> str | None:
        """The profile's root entity, where the profile names one.

        Public so a host need not read ``_spec`` and ``_loader`` to find it.

        Asked of the facade's own injected loader — building a fresh
        ``SpecLoader`` here silently ignored whatever loader the caller
        composed, so a facade over a custom source answered this one question
        from the default filesystem instead.
        """
        if self._spec is not None and self._spec.root_entity:
            return str(self._spec.root_entity)

        from metaseed.specs.loader import SpecLoadError

        try:
            spec = self._loader.load_profile(self.version, self.profile)
        except (SpecLoadError, OSError):
            return None
        if spec is None:
            return None
        return str(spec.root_entity) if spec.root_entity else None

    def load_yaml(self: Self, path: str | Path) -> int:
        """Load entities from a YAML dataset file.

        Args:
            path: Path to the YAML file containing entity data.

        Returns:
            Number of entities loaded.

        Example:
            >>> graph = EntityGraph("miappe", "1.2")
            >>> graph.load_yaml("my-dataset.yaml")
        """
        data = read_yaml(path)

        # A list, or a mapping with "entities", is the store's serialization.
        if isinstance(data, list):
            return self.load_from_dict(data)
        if isinstance(data, dict) and "entities" in data:
            return self.load_from_dict(data["entities"])
        if not isinstance(data, dict):
            return 0
        if is_serialized([data]):
            return self.load_from_dict([data])

        # Anything else is a natural nested document: an Investigation with its
        # studies inside it, which is how every shipped example and every
        # hand-written dataset is written. Carrying no ``_type`` keys, it was
        # handed to load_from_dict, which skipped every entity and returned zero
        # without saying anything (#246).
        return self.load_nested(data)

    @classmethod
    def from_yaml(cls, path: str | Path) -> Self:
        """Build from a custom spec YAML file.

        Args:
            path: Path to the profile spec YAML file.

        Returns:
            An instance of this class configured with the custom spec.

        Raises:
            SpecLoadError: When the file is not a profile, or fails a check
                loading it would apply.

        Example:
            >>> graph = EntityGraph.from_yaml("my-custom-spec.yaml")
        """
        from metaseed.specs.loader import SpecLoadError, parse_profile_text

        # Read as the loader reads a profile, so a rule's pattern, enum or
        # range lands on its field here too: the engine leaves those to the
        # field and enforced none of them on this path (#748).
        profile_path = Path(path)
        spec = parse_profile_text(
            profile_path.read_text(encoding="utf-8"), profile_path, str(profile_path)
        )
        if spec is None:
            raise SpecLoadError(f"Empty profile file: {profile_path}")
        return cls(spec.name, spec=spec)

    def clear(self: Self) -> None:
        """Clear all stored entity instances."""
        self._store.clear()

    # ========================================================================
    # Tree and Graph Methods
    # ========================================================================

    def get_tree(self: Self, *, with_data: bool = False) -> list[dict[str, Any]]:
        """Get hierarchical tree for visualization.

        Returns tree structure starting from root nodes, with each node
        containing its children recursively.

        Args:
            with_data: Also give each node its ``parent_id`` and stored values.

        Returns:
            List of dicts representing the tree structure:
            [{"id": "...", "entity_type": "...", "label": "...", "children": [...]}]
        """
        return get_tree(self._store, self._entities, with_data=with_data)

    def to_graph(self: Self) -> dict[str, Any]:
        """Export entity graph in vis.js format.

        Builds nodes and edges for visualization. Includes:
        - Containment edges (parent-child, solid lines)
        - Reference edges (entity references, dashed lines)

        Returns:
            Dictionary with 'nodes' and 'edges' lists for vis.js, and
            'entity_types', the profile's entity types in specification order.
        """
        return to_graph(self._store, self._entities)

    # ========================================================================
    # Properties
    # ========================================================================

    def _identifier_field_of(self: Self, entity_name: str) -> str | None:
        """The identifier field of ``entity_name``, for references naming only an entity.

        Resolved when asked, not when helpers are built, so the order entities
        are declared in does not matter.
        """
        helper = self._entities.get(entity_name)
        if helper is None:
            lowered = entity_name.lower()
            helper = next(
                (h for n, h in self._entities.items() if n.lower() == lowered), None
            )
        return helper.identifier_field if helper else None

    @property
    def profile_spec(self: Self) -> Any:
        """The in-memory ProfileSpec this graph was built from, or ``None``.

        Set for a graph composed with a supplied spec (``from_spec`` /
        ``from_yaml`` / an importer-derived profile); ``None`` for one that
        loads by name. Public so consumers stop reaching for ``_spec``.
        """
        return self._spec

    def resolve_profile_spec(self: Self) -> ProfileSpec:
        """The profile this graph was built from, whichever way it was given.

        The supplied spec where there is one (``profile_spec``), otherwise the
        one this graph's loader reads for its profile version.
        """
        if self._spec is not None:
            return self._spec
        return self._loader.load_profile(self._version, self._profile)

    @property
    def profile(self: Self) -> str:
        """Profile name."""
        return self._profile

    @property
    def version(self: Self) -> str:
        """Profile version."""
        return self._version

    @property
    def entities(self: Self) -> list[str]:
        """List of available entity names in hierarchical order."""
        return list(self._entities.keys())

    @property
    def _instances(self: Self) -> dict[str, EntityNode]:
        """Direct access to entity instances (for backward compatibility).

        Prefer using get_entity(), get_roots(), etc. for new code.
        """
        return self._store._instances

    @property
    def _index(self: Self) -> dict[str, str]:
        """Direct access to identifier index (for backward compatibility).

        Prefer using get_entity_by_ref() for new code.
        """
        return self._store._index

    def get_helper(self: Self, entity_type: str) -> EntityHelper | None:
        """Get an EntityHelper by entity type name.

        Matches exactly first, then case-insensitively, as looking a helper up
        by attribute on ``ProfileFacade`` always has.

        Args:
            entity_type: Name of the entity type.

        Returns:
            EntityHelper if found, None otherwise.
        """
        helper = self._entities.get(entity_type)
        if helper is not None:
            return helper
        folded = entity_type.lower()
        return next(
            (h for name, h in self._entities.items() if name.lower() == folded), None
        )

    def uses_ownership(self: Self) -> bool:
        """Whether the profile declares any ``owns`` containment markers (#137).

        When it does, containment is fully declared and a consumer should honour
        the markers strictly -- including that an entity with no marked field has
        no tree children. When it does not, no field is marked and consumers fall
        back to treating every nested field as containment.
        """
        return any(
            f.owns for helper in self._entities.values() for f in helper._spec.fields
        )

    def require_helper(self: Self, entity_type: str) -> EntityHelper:
        """Resolve an entity helper or raise with the profile's vocabulary.

        Matches exactly first, then case-insensitively. When no entity type
        matches, raises a ValueError that names the supported types (and a
        closest-match suggestion) so a caller -- including an LLM driving the
        MCP tools -- learns what the active profile expects instead of getting
        a dead-end rejection.

        Args:
            entity_type: The requested entity type name.

        Returns:
            The matching EntityHelper.

        Raises:
            ValueError: If no entity type matches the active profile's spec.
        """
        helper = self._entities.get(entity_type)
        if helper is None:
            for name, candidate in self._entities.items():
                if name.lower() == entity_type.lower():
                    helper = candidate
                    break
        if helper is None:
            raise ValueError(self._unknown_entity_type_message(entity_type))
        return helper

    def _unknown_entity_type_message(self: Self, entity_type: str) -> str:
        """Build a corrective message for an unsupported entity type."""
        supported = self.entities
        message = (
            f"Entity type '{entity_type}' is not supported by profile "
            f"'{self._profile}' v{self._version}. "
            f"Supported types: {', '.join(supported)}."
        )
        closest = difflib.get_close_matches(entity_type, supported, n=1)
        if closest:
            message += f" Did you mean '{closest[0]}'?"
        return message

    def __repr__(self: Self) -> str:
        return (
            f"<{type(self).__name__}: {self._profile} v{self._version} "
            f"({len(self._entities)} entities)>"
        )
