"""Public API client for metaseed.

This module provides MetaseedClient, a clean entry point for working with
metadata schemas and entities. It is the one way into the engine
(:class:`~metaseed.engine.EntityGraph`) and gives it a stable public interface
(ADR 008).

Example:
    >>> from metaseed import MetaseedClient
    >>> client = MetaseedClient("miappe", "1.2")
    >>> client.list_entity_types()
    ['Investigation', 'Study', 'Person', ...]
    >>> inv = client.create_entity(
    ...     "Investigation",
    ...     {"unique_id": "INV-001", "title": "My Study"}
    ... )
    >>> client.validate()
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Self

from pydantic import ValidationError as PydanticValidationError

from metaseed.api.entities import Entity, EntityNode
from metaseed.api.errors import (
    EntityNotFoundError,
    EntityTypeNotFoundError,
    InvalidSpecError,
    ParentFieldError,
    ProfileNotFoundError,
    ValidationError,
)
from metaseed.api.schema import EntitySchema, FieldInfo
from metaseed.api.serialization import SerializationMixin
from metaseed.api.validation import ValidationMixin

if TYPE_CHECKING:
    from collections.abc import Mapping

    from metaseed.engine import EntityGraph
    from metaseed.engine.link_report import LinkReport
    from metaseed.engine.node import EntityNode as InternalEntityNode
    from metaseed.provenance import ImportOrigin
    from metaseed.specs.schema import ProfileSpec


class MetaseedClient(SerializationMixin, ValidationMixin):
    """Clean public API for metaseed metadata management.

    MetaseedClient provides a single entry point for working with metadata
    schemas, creating entities, and validating data. It is built on the engine
    (``EntityGraph``) and gives it a stable, documented public interface.

    This is the recommended way to use metaseed programmatically. For
    interactive use in Jupyter notebooks, the ProfileFacade convenience
    functions (miappe(), isa(), etc.) may be more convenient.

    Example:
        >>> from metaseed import MetaseedClient
        >>>
        >>> # Create client for MIAPPE profile
        >>> client = MetaseedClient("miappe", "1.2")
        >>>
        >>> # Create entities
        >>> inv = client.create_entity("Investigation", {
        ...     "unique_id": "INV-001",
        ...     "title": "Drought Tolerance Study"
        ... })
        >>>
        >>> # Add child entity
        >>> study = client.create_entity("Study", {
        ...     "unique_id": "STU-001",
        ...     "title": "Field Trial 2024"
        ... }, parent_id=inv.id)
        >>>
        >>> # Validate all entities
        >>> result = client.validate()
        >>> if not result.valid:
        ...     for issue in result.issues:
        ...         print(f"{issue.field}: {issue.message}")

    Attributes:
        profile: Name of the loaded profile.
        version: Version of the loaded profile.
    """

    _graph: EntityGraph

    #: The public record this dataset was imported from; set by importers, and
    #: ``None`` for a dataset built any other way. A class default, so the
    #: constructors that bypass ``__init__`` have it too.
    origin: ImportOrigin | None = None

    def __init__(self, profile: str, version: str | None = None) -> None:
        """Initialize the client with a profile.

        Args:
            profile: Profile name (e.g., "miappe", "isa", "ena").
            version: Profile version. If None, uses the latest available.

        Raises:
            ProfileNotFoundError: If profile or version not found.
            InvalidSpecError: If the profile is there but cannot be read; the
                message is the loader's reason (#758).
        """
        from metaseed.engine import EntityGraph
        from metaseed.specs.loader import ProfileMissingError, SpecLoadError

        try:
            self._graph = EntityGraph(profile, version)
        except ProfileNotFoundError:
            raise
        except ProfileMissingError as e:
            raise ProfileNotFoundError(profile, version) from e
        except (SpecLoadError, ValueError) as e:
            raise InvalidSpecError(str(e)) from e
        self._schemas: dict[str, EntitySchema] = {}

    @classmethod
    def _over(cls, graph: EntityGraph) -> MetaseedClient:
        """A client over ``graph``, for the constructors that build their own."""
        instance = cls.__new__(cls)
        instance._graph = graph
        instance._schemas = {}
        return instance

    @classmethod
    def from_spec(cls, spec: dict[str, Any] | ProfileSpec) -> MetaseedClient:
        """Create client from a custom spec dictionary.

        Use this method when working with custom or dynamically-generated
        schemas that are not installed as profile files.

        Args:
            spec: Profile specification as a dict or ProfileSpec object.

        Returns:
            MetaseedClient configured with the custom spec.

        Example:
            >>> spec = {
            ...     "version": "1.0",
            ...     "name": "custom",
            ...     "entities": {
            ...         "Sample": {
            ...             "fields": [
            ...                 {"name": "id", "type": "string", "required": True}
            ...             ]
            ...         }
            ...     }
            ... }
            >>> client = MetaseedClient.from_spec(spec)
        """
        from metaseed.engine import EntityGraph
        from metaseed.specs.loader import SpecLoadError
        from metaseed.specs.schema import ProfileSpec as ProfileSpecCls

        try:
            if isinstance(spec, dict):
                spec = ProfileSpecCls(
                    **spec
                )  # pydantic ValidationError is a ValueError
            instance = cls._over(EntityGraph(spec.name, spec=spec))
        except (ValueError, SpecLoadError) as e:
            raise InvalidSpecError(str(e)) from e
        return instance

    @classmethod
    def from_yaml(cls, path: str) -> MetaseedClient:
        """Create client from a custom spec YAML file.

        Args:
            path: Path to the profile spec YAML file.

        Returns:
            MetaseedClient configured with the custom spec.

        Example:
            >>> client = MetaseedClient.from_yaml("my-custom-spec.yaml")
        """
        import yaml

        from metaseed.engine import EntityGraph
        from metaseed.specs.loader import SpecLoadError

        try:
            instance = cls._over(EntityGraph.from_yaml(path))
        except (OSError, ValueError, SpecLoadError, yaml.YAMLError) as e:
            raise InvalidSpecError(str(e)) from e
        return instance

    # ========================================================================
    # Entity CRUD Operations
    # ========================================================================

    def create_entity(
        self: Self,
        entity_type: str,
        data: dict[str, Any],
        parent_id: str | None = None,
        skip_validation: bool = False,
        parent_field: str | None = None,
    ) -> Entity:
        """Create a new entity instance.

        Creates an entity of the specified type with the provided data.
        By default, the entity is validated against the schema.

        Args:
            entity_type: Type of entity to create (e.g., "Investigation").
            data: Field values for the entity.
            parent_id: Optional parent entity ID for hierarchical linking.
            skip_validation: If True, skip Pydantic validation.
            parent_field: The parent's field the entity goes into; required
                when the parent holds its type in several fields (ADR 006).

        Returns:
            The created Entity.

        Raises:
            EntityTypeNotFoundError: If entity_type not found in profile.
            EntityNotFoundError: If no entity has ``parent_id``.
            ParentFieldError: If ``parent_field`` does not hold the type, or
                none is named and several fields do.
            ValidationError: If data fails schema validation.

        Example:
            >>> inv = client.create_entity("Investigation", {
            ...     "unique_id": "INV-001",
            ...     "title": "My Study"
            ... })
        """
        from metaseed.engine.linking import ParentFieldChoiceError, UnknownParentError

        entity_type = self._validate_entity_type(entity_type)
        try:
            node = self._graph.add_entity(
                entity_type,
                data,
                parent_id=parent_id,
                skip_validation=skip_validation,
                parent_field=parent_field,
            )
        except PydanticValidationError as e:
            raise self._translate_validation_error(e) from e
        except UnknownParentError as e:
            raise EntityNotFoundError(e.parent_id) from e
        except ParentFieldChoiceError as e:
            raise ParentFieldError(str(e)) from e
        return self._convert_node(node)

    def get_entity(self: Self, entity_id: str) -> Entity:
        """Get an entity by its ID.

        Args:
            entity_id: The entity ID to retrieve.

        Returns:
            The Entity if found.

        Raises:
            EntityNotFoundError: If entity not found.
        """
        node = self._graph.get_entity(entity_id)
        if node is None:
            raise EntityNotFoundError(entity_id)
        return self._convert_node(node)

    def update_entity(
        self: Self,
        entity_id: str,
        data: dict[str, Any],
        skip_validation: bool = False,
    ) -> Entity:
        """Update an existing entity's data.

        Replaces all field values with the provided data.

        Args:
            entity_id: ID of the entity to update.
            data: New field values.
            skip_validation: If True, skip Pydantic validation.

        Returns:
            The updated Entity.

        Raises:
            EntityNotFoundError: If entity not found.
            ValidationError: If data fails schema validation.

        Example:
            >>> client.update_entity(inv.id, {
            ...     "unique_id": "INV-001",
            ...     "title": "Updated Title"
            ... })
        """
        try:
            node = self._graph.update_entity(entity_id, data, skip_validation)
        except PydanticValidationError as e:
            raise self._translate_validation_error(e) from e
        if node is None:
            raise EntityNotFoundError(entity_id)
        return self._convert_node(node)

    def delete_entity(self: Self, entity_id: str) -> None:
        """Delete an entity and all its children.

        Args:
            entity_id: ID of the entity to delete.

        Raises:
            EntityNotFoundError: If entity not found.
        """
        if not self._graph.delete_entity(entity_id):
            raise EntityNotFoundError(entity_id)

    def name_in_parent(self: Self, entity_id: str) -> str | None:
        """Write the record's identifier into the parent field that holds it.

        ``create_entity`` places a child under its parent without changing
        the parent's values. This names the child there as well: an
        exactly-one field keeps the first child it names, a list field gains
        the child once. ``delete_entity`` takes the name out again.

        Args:
            entity_id: ID of the child record.

        Returns:
            The parent field that names the record, or None for a record
            without a parent or a parent without a field for its type.

        Raises:
            EntityNotFoundError: If entity not found.
            ParentFieldError: If several parent fields hold the record's type
                and the record was created into none of them.
        """
        from metaseed.engine.linking import ParentFieldChoiceError

        try:
            return self._graph.name_in_parent(entity_id)
        except KeyError:
            raise EntityNotFoundError(entity_id) from None
        except ParentFieldChoiceError as e:
            raise ParentFieldError(str(e)) from e

    def remove_undeclared(self: Self, entity_id: str, field: str) -> None:
        """Remove a value stored under a field the profile does not define.

        A loaded entity keeps such values (``Entity.undeclared``) so a save
        does not lose them; this is how one is let go.

        Args:
            entity_id: ID of the entity.
            field: The undeclared field name.

        Raises:
            EntityNotFoundError: If the entity is not found.
        """
        if self._graph.get_entity(entity_id) is None:
            raise EntityNotFoundError(entity_id)
        self._graph.remove_undeclared(entity_id, field)

    # ========================================================================
    # Tree Operations
    # ========================================================================

    def get_tree(self: Self) -> list[EntityNode]:
        """Get the entity tree starting from root nodes.

        Returns:
            List of root EntityNodes with their children.
        """
        tree_dicts = self._graph.get_tree(with_data=True)
        return [self._dict_to_node(d) for d in tree_dicts]

    def get_children(self: Self, entity_id: str) -> list[EntityNode]:
        """Get direct children of an entity.

        Args:
            entity_id: ID of the parent entity.

        Returns:
            List of child EntityNodes.
        """
        nodes = self._graph.get_children(entity_id)
        return [self._convert_to_entity_node(n) for n in nodes]

    def get_roots(self: Self) -> list[EntityNode]:
        """Get all root entities (entities without parents).

        Returns:
            List of root EntityNodes.
        """
        nodes = self._graph.get_roots()
        return [self._convert_to_entity_node(n) for n in nodes]

    def get_entity_label(self: Self, entity_id: str) -> str:
        """Get the display label for an entity.

        Args:
            entity_id: ID of the entity.

        Returns:
            Display label string.

        Raises:
            EntityNotFoundError: If entity not found.
        """
        node = self._graph.get_entity(entity_id)
        if node is None:
            raise EntityNotFoundError(entity_id)

        return self._graph.entity_label(node)

    # ========================================================================
    # Schema Introspection
    # ========================================================================

    def list_entity_types(self: Self) -> list[str]:
        """List all entity types in the profile.

        Returns:
            List of entity type names.

        Example:
            >>> client.list_entity_types()
            ['Investigation', 'Study', 'Person', 'Sample', ...]
        """
        return self._graph.entities

    def get_entity_fields(self: Self, entity_type: str) -> list[FieldInfo]:
        """Get field information for an entity type.

        Args:
            entity_type: Name of the entity type.

        Returns:
            List of FieldInfo objects describing each field.

        Raises:
            EntityTypeNotFoundError: If entity type not found.

        Example:
            >>> fields = client.get_entity_fields("Investigation")
            >>> for f in fields:
            ...     print(f"{f.name}: {f.type}")
        """
        entity_type = self._validate_entity_type(entity_type)
        helper = self._graph.require_helper(entity_type)

        return [
            FieldInfo(**helper.field_info(field_name))
            for field_name in helper.all_fields
        ]

    def get_entity_schema(self: Self, entity_type: str) -> EntitySchema:
        """Get complete schema information for an entity type.

        Args:
            entity_type: Name of the entity type.

        Returns:
            EntitySchema with full schema information.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        entity_type = self._validate_entity_type(entity_type)
        # A client's profile does not change, so neither does a type's schema;
        # the web tables ask for it once per row.
        schemas = self._schemas
        if entity_type in schemas:
            return schemas[entity_type]
        helper = self._graph.require_helper(entity_type)

        fields = tuple(self.get_entity_fields(entity_type))

        schemas[entity_type] = EntitySchema(
            name=helper.name,
            description=helper.description,
            ontology_term=helper.ontology_term,
            fields=fields,
            required_fields=tuple(helper.required_fields),
            optional_fields=tuple(helper.optional_fields),
            nested_fields=MappingProxyType(dict(helper.nested_fields)),
            child_fields=MappingProxyType(dict(helper.child_fields)),
            reference_fields=MappingProxyType(dict(helper.reference_fields)),
            identifier_field=helper.identifier_field,
            external_reference_fields=frozenset(helper.external_reference_fields),
        )
        return schemas[entity_type]

    def find_entity_schema(self: Self, entity_type: str) -> EntitySchema | None:
        """The schema of ``entity_type``, or None for a type the profile lacks.

        For a host that reads stored or submitted data whose types it has not
        checked; :meth:`get_entity_schema` raises instead.
        """
        try:
            return self.get_entity_schema(entity_type)
        except EntityTypeNotFoundError:
            return None

    def holds_exactly_one(self: Self, entity_type: str, field: str) -> bool:
        """Whether ``field`` of ``entity_type`` holds exactly one entity.

        The shape rule of ADR 005: a field declared ``type: entity`` holds one
        child, so a form must not offer a second and a route must not add one.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        from metaseed.engine.linking import holds_exactly_one

        entity_type = self._validate_entity_type(entity_type)
        return holds_exactly_one(self._graph.require_helper(entity_type), field)

    def choose_parent_field(
        self: Self, parent_type: str, child_type: str, requested: str | None = None
    ) -> str | None:
        """The field of ``parent_type`` a new child of ``child_type`` goes into.

        ``requested`` is used when it holds the child's type. Without one, the
        parent's single field for that type is used (ADR 006).

        Returns:
            The field name, or ``None`` when the parent holds no such type.

        Raises:
            EntityTypeNotFoundError: If the parent type is not found.
            ParentFieldError: If ``requested`` does not hold the child's type,
                or none is requested and several fields do.
        """
        from metaseed.engine.linking import ParentFieldChoiceError, choose_parent_field

        parent_type = self._validate_entity_type(parent_type)
        try:
            return choose_parent_field(
                self._graph.require_helper(parent_type), child_type, requested
            )
        except ParentFieldChoiceError as e:
            raise ParentFieldError(str(e)) from e

    def check_data(
        self: Self, entity_type: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        """``data`` as the model of ``entity_type`` normalizes it; nothing is stored.

        What a form does before it stores a record.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
            ValidationError: If the model refuses a value; its ``errors`` name
                each field.
        """
        entity_type = self._validate_entity_type(entity_type)
        try:
            instance = self._graph.require_helper(entity_type).create(**data)
        except PydanticValidationError as e:
            raise self._translate_validation_error(e) from e
        values: dict[str, Any] = instance.model_dump(exclude_none=True)
        return values

    def parent_links(self: Self, entity_type: str, parent_type: str) -> dict[str, str]:
        """The fields of ``entity_type`` that link a record to a parent of ``parent_type``.

        Each is a single-valued reference to the parent's type, which the engine
        sets from the record's place in the tree (#879).

        Returns:
            ``{field: target_field}``, e.g. ``{"investigation_id": "unique_id"}``.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        entity_type = self._validate_entity_type(entity_type)
        return self._graph.require_helper(entity_type).parent_links(parent_type)

    def parent_named_by(
        self: Self, entity_type: str, data: Mapping[str, Any]
    ) -> str | None:
        """The record a new ``entity_type`` with ``data`` would be placed under.

        The record a reference field of ``data`` names (a Sample's
        ``study_ref`` naming a Study): the parent ``create_entity`` chooses
        when none is given, found before anything is stored.

        Returns:
            The parent record's ID, or None when no reference names a stored
            record.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        entity_type = self._validate_entity_type(entity_type)
        return self._graph.parent_from_references(entity_type, dict(data))

    def identifier_of(
        self: Self, entity_type: str, data: Mapping[str, Any]
    ) -> str | None:
        """The identifier a reference names a record of ``entity_type`` by.

        The value of the type's identifier field when it is a scalar; None for
        a draft without one, or where the field holds an embedded record.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        from metaseed.engine.flat_format import reference_value

        return reference_value(self.get_entity_schema(entity_type), dict(data))

    def label_of(self: Self, entity_type: str, data: Mapping[str, Any]) -> str:
        """The label a record of ``entity_type`` with ``data`` gets, stored or not.

        For a row a form holds before it is stored, labelled as the tree labels
        a stored record.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        entity_type = self._validate_entity_type(entity_type)
        return self._graph.require_helper(entity_type).get_label(dict(data))

    def get_entity_data(
        self: Self, entity_id: str, *, with_children: bool = False
    ) -> dict[str, Any]:
        """An entity's field values as plain data.

        Args:
            entity_id: The entity's id.
            with_children: Also put each child's values into the field that
                holds it, one level deep.

        Raises:
            EntityNotFoundError: If no entity has this id.
        """
        from metaseed.engine.children import data_with_children, instance_data

        node = self._graph.get_entity(entity_id)
        if node is None:
            raise EntityNotFoundError(entity_id)
        if with_children:
            return data_with_children(node, self._graph)
        return instance_data(node.instance)

    def load_nested(
        self: Self, document: dict[str, Any], entity_type: str | None = None
    ) -> int:
        """Load a document whose children are embedded in their parents.

        Args:
            document: The root entity's values, with its children nested in
                the fields that hold them.
            entity_type: What the root is; the profile's root entity when
                omitted.

        Returns:
            How many entities were loaded.
        """
        return self._graph.load_nested(document, entity_type)

    def to_graph(self: Self) -> dict[str, Any]:
        """The dataset as nodes and edges: containment and references.

        Returns:
            ``{"nodes": [...], "edges": [...], "entity_types": [...]}``, as a
            host draws them; ``entity_types`` is every entity type of the
            profile in specification order, for the legend.
        """
        return self._graph.to_graph()

    def unresolved_references(self: Self) -> list[str]:
        """Each reference that names no record of the dataset, as a line.

        What an import reports once it has loaded the records: the record, the
        field by its label, and what it names, for example *ObservationUnit
        OU-1, Biological material ID: Reference not found:
        BiologicalMaterial.unique_id 'BM-404'*. The reference-integrity pass
        :meth:`validate` runs, so the import and **Validate** agree.

        Returns:
            One line per reference, in the order the pass finds them.
        """
        errors, _ = self._dataset_level_issues()
        lines = []
        for issue in errors:
            if issue.rule != "reference_integrity" or issue.entity_id is None:
                continue
            node = self._graph.get_entity(issue.entity_id)
            entity_type = node.entity_type if node else "Record"
            schema = self.find_entity_schema(entity_type)
            field = schema.field_label(issue.field) if schema else issue.field
            label = self.get_entity_label(issue.entity_id)
            lines.append(f"{entity_type} {label}, {field}: {issue.message}")
        return lines

    def link_report(self: Self) -> LinkReport:
        """The dataset's links: what is left unplaced and what could be linked.

        The report the CLI's ``datasets links`` and the MCP tool
        ``validate_relationships`` print.

        Returns:
            ``unplaced``, the entities at the top of the dataset whose type the
            profile places under a parent; ``warnings``, the links the profile
            makes possible and the dataset leaves unset, as advice.
        """
        from metaseed.engine.link_report import link_report

        return link_report(self._graph)

    def export_filename(self: Self, extension: str) -> str:
        """The name a download of this dataset is given.

        ``YYMMDD-<profile>-<version>-<root>.<extension>``: today's date (UTC),
        the profile, its version with dots as hyphens, and the value of the
        first root record's identifier field (the field a reference to it
        names) with ``/`` and ``:`` replaced and cut to 30 characters, or
        ``export`` when there is none.

        Args:
            extension: The file extension, without the dot.

        Returns:
            The file name.
        """
        root = "export"
        roots = self.get_roots()
        if roots:
            entity = self.get_entity(roots[0].id)
            field = self._graph.require_helper(entity.entity_type).identifier_field
            identifier = entity.data.get(field) if field else None
            if identifier:
                root = str(identifier).replace("/", "-").replace(":", "-")[:30]
        date = datetime.now(UTC).strftime("%y%m%d")
        version = self.version.replace(".", "-")
        return f"{date}-{self.profile}-{version}-{root}.{extension}"

    # ========================================================================
    # Properties
    # ========================================================================

    @property
    def profile(self: Self) -> str:
        """Profile name."""
        return self._graph.profile

    @property
    def version(self: Self) -> str:
        """Profile version."""
        return self._graph.version

    @property
    def profile_spec(self: Self) -> ProfileSpec:
        """The profile this client validates against, as a copy.

        A copy, so a caller cannot change the profile the engine checks
        entities against.
        """
        return self._graph.resolve_profile_spec().model_copy(deep=True)

    @property
    def root_entity(self: Self) -> str | None:
        """The profile's root entity type, or ``None`` where it names none."""
        return self._graph.root_entity()

    def get_model(self: Self, entity_type: str) -> Any:
        """Get the Pydantic model class for an entity type.

        Args:
            entity_type: Name of the entity type.

        Returns:
            The Pydantic model class.

        Raises:
            EntityTypeNotFoundError: If entity type not found.
        """
        entity_type = self._validate_entity_type(entity_type)
        helper = self._graph.require_helper(entity_type)
        return helper.model

    # ========================================================================
    # Private Helpers
    # ========================================================================

    @staticmethod
    def _translate_validation_error(
        error: PydanticValidationError,
    ) -> ValidationError:
        """Translate a pydantic ValidationError into the public ValidationError.

        Args:
            error: The pydantic validation error raised by model construction.

        Returns:
            A public ``metaseed.api.errors.ValidationError`` carrying structured
            per-field error details.
        """
        errors = [
            {
                "field": ".".join(str(loc) for loc in err["loc"]),
                "message": err["msg"],
                "rule": err["type"],
            }
            for err in error.errors()
        ]
        return ValidationError(errors)

    def _validate_entity_type(self: Self, entity_type: str) -> str:
        """Validate an entity type and return its canonical name.

        Entity types are matched case-insensitively, but the canonical
        (exact-case) name from the profile is returned so callers store and
        query entities consistently.

        Args:
            entity_type: The entity type name to validate, in any casing.

        Returns:
            The canonical entity-type name as defined in the profile.

        Raises:
            EntityTypeNotFoundError: If no entity type matches, ignoring case.
        """
        if entity_type in self._graph.entities:
            return entity_type
        for name in self._graph.entities:
            if name.lower() == entity_type.lower():
                return name
        raise EntityTypeNotFoundError(entity_type, self._graph.profile)

    def _convert_node(self: Self, node: InternalEntityNode) -> Entity:
        """Convert internal EntityNode to public Entity."""
        return Entity(
            id=node.id,
            entity_type=node.entity_type,
            data=self._get_instance_data(node.instance),
            parent_id=node.parent_id,
            undeclared=copy.deepcopy(node.undeclared),
        )

    def _convert_to_entity_node(self: Self, node: InternalEntityNode) -> EntityNode:
        """Convert internal EntityNode to public EntityNode."""
        return EntityNode(
            id=node.id,
            entity_type=node.entity_type,
            label=node.label,
            has_children=bool(node.children),
            children=[self._convert_to_entity_node(c) for c in node.children],
            parent_field=node.parent_field,
        )

    def _dict_to_node(self: Self, d: dict[str, Any]) -> EntityNode:
        """Convert tree dict to EntityNode."""
        return EntityNode(
            id=d["id"],
            entity_type=d["entity_type"],
            label=d["label"],
            has_children=d.get("has_children", False),
            children=[self._dict_to_node(c) for c in d.get("children", [])],
            parent_field=d.get("parent_field"),
            parent_id=d.get("parent_id"),
            data=MappingProxyType(d.get("data", {})),
        )

    def __repr__(self: Self) -> str:
        """Return string representation."""
        return f"<MetaseedClient: {self._graph.profile} v{self._graph.version}>"
