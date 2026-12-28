"""The engine's view of one entity type: its spec, its model and its links.

The engine builds records with :meth:`EntityHelper.create` and reads a type's
nested, child and reference fields from it. The interactive members a notebook
uses (help, examples, term checks) are on :class:`metaseed.facade.EntityType`.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from typing import Annotated, Any, Self

from pydantic import BaseModel, TypeAdapter
from pydantic import ValidationError as PydanticValidationError

from metaseed.specs.schema import (
    PRIMITIVE_TYPES,
    EntitySpec,
    FieldType,
    identifying_field,
)

#: The field types a permissive write converts when the value is accepted (#851).
_CONVERTED_TYPES = frozenset(
    {
        FieldType.DATE,
        FieldType.DATETIME,
        FieldType.INTEGER,
        FieldType.FLOAT,
        FieldType.BOOLEAN,
    }
)

__all__ = ["EntityHelper"]


class EntityHelper:
    """The spec, model, field kinds and links of one entity type, for the engine."""

    def __init__(
        self: Self,
        entity_name: str,
        spec: EntitySpec,
        model: type[BaseModel],
        profile: str,
        version: str,
        identifier_of: Callable[[str], str | None] | None = None,
    ) -> None:
        """Initialize the entity helper.

        Args:
            entity_name: Name of the entity (e.g., "Investigation").
            spec: Entity specification from YAML.
            model: Generated Pydantic model class.
            profile: Profile name (e.g., "miappe", "isa").
            version: Profile version (e.g., "1.1").
            identifier_of: Resolves another entity's identifier field by name,
                for a ``reference`` that names only the entity. The facade
                supplies it; without one such a reference has no target field.
        """
        self._name = entity_name
        self._spec = spec
        self._model = model
        self._profile = profile
        self._version = version
        self._identifier_of = identifier_of
        self._scalar_adapters: dict[str, TypeAdapter[Any]] | None = None

    @property
    def name(self: Self) -> str:
        """Entity name."""
        return self._name

    @property
    def model(self: Self) -> type[BaseModel]:
        """The generated Pydantic model for this entity type."""
        return self._model

    @property
    def spec(self: Self) -> EntitySpec:
        """The entity spec this helper was built from.

        Exposed so a caller can validate against the spec the facade already
        holds rather than re-resolving one by name.
        """
        return self._spec

    @property
    def description(self: Self) -> str:
        """Entity description from spec."""
        return self._spec.description

    @property
    def ontology_term(self: Self) -> str | None:
        """Ontology term for this entity."""
        return self._spec.ontology_term

    @property
    def required_fields(self: Self) -> list[str]:
        """List of required field names."""
        return [f.name for f in self._spec.fields if f.required]

    @property
    def optional_fields(self: Self) -> list[str]:
        """List of optional field names."""
        return [f.name for f in self._spec.fields if not f.required]

    @property
    def all_fields(self: Self) -> list[str]:
        """List of all field names."""
        return [f.name for f in self._spec.fields]

    @property
    def nested_fields(self: Self) -> dict[str, str]:
        """Fields that contain nested entities. Returns {field_name: entity_type}."""
        nested = {}
        for f in self._spec.fields:
            if f.type == FieldType.LIST and f.items:
                if f.items not in PRIMITIVE_TYPES:
                    nested[f.name] = f.items
            elif f.type == FieldType.ENTITY and f.items:
                nested[f.name] = f.items
        return nested

    @property
    def single_entity_fields(self: Self) -> set[str]:
        """Nested fields that hold exactly ONE child (``type: entity``).

        The subset of :attr:`nested_fields` whose value is a scalar reference,
        not a list — a writer that appends to one of these corrupts its shape.
        """
        return {
            f.name for f in self._spec.fields if f.type == FieldType.ENTITY and f.items
        }

    @property
    def owned_child_fields(self: Self) -> dict[str, str]:
        """Nested fields explicitly marked ``owns: true`` -- possibly empty.

        Unlike :attr:`child_fields`, this never falls back to all nested fields.
        It lets a profile that uses ownership markers say an entity has *no*
        tree children (e.g. one whose only nested fields are embedded
        value-objects like OntologyAnnotation/Comment), which the all-or-nothing
        fallback of ``child_fields`` cannot express.
        """
        return {
            f.name: f.items
            for f in self._spec.fields
            if f.owns and f.is_nested() and f.items
        }

    @property
    def child_fields(self: Self) -> dict[str, str]:
        """Owning-parent (containment) relationship fields {field_name: entity_type}.

        When any nested field on the entity is marked ``owns: true`` in the spec,
        only the owned fields are returned — letting a consumer identify the
        containment relationships and skip plain lookups (e.g. an entity-typed
        reference to an OntologyAnnotation) without heuristics (#137). When no
        nested field is marked, every nested field is returned, so
        ``child_fields`` equals :attr:`nested_fields` for un-migrated profiles.
        """
        owned = {
            f.name: f.items
            for f in self._spec.fields
            if f.owns and f.is_nested() and f.items
        }
        if owned:
            return owned
        return self.nested_fields

    @property
    def reference_fields(self: Self) -> dict[str, tuple[str, str]]:
        """Fields that reference other entities by ID.

        Returns {field_name: (target_entity, target_field)}.
        Example: {"sample_ref": ("Sample", "alias")}

        Uses the `reference` field in specs: ``Entity.field``, or ``Entity``
        alone, which names that entity's identifier field -- the form
        template-bound profiles use for their ``Input`` lists. The bare form
        was dropped here, so the graph drew no edge for it and the pickers
        did not offer its targets.
        """
        refs = {}
        for f in self._spec.fields:
            if not f.reference:
                continue
            match f.reference.split(".", 1):
                case [entity, target]:
                    refs[f.name] = (entity, target)
                case [entity]:
                    identifier = (
                        self._identifier_of(entity) if self._identifier_of else None
                    )
                    refs[f.name] = (entity, identifier or "")
        return refs

    def parent_links(self: Self, parent_type: str) -> dict[str, str]:
        """The fields naming a parent of ``parent_type``, each with what it names.

        A record's parent link is a single-valued reference to the type it is
        nested under (#879). Chosen by what the field references, never by its
        name. A list-valued reference names a selection of records, as MIAPPE's
        ``Event.observation_unit_ids`` does, and is never one.

        Args:
            parent_type: The entity type the record sits under.

        Returns:
            ``{field: target_field}``, e.g. ``{"investigation_id": "unique_id"}``.
        """
        lists = {f.name for f in self._spec.fields if f.type == FieldType.LIST}
        return {
            field: target_field
            for field, (target_type, target_field) in self.reference_fields.items()
            if target_type == parent_type and field not in lists
        }

    @property
    def external_reference_fields(self: Self) -> set[str]:
        """Reference fields whose target may live outside the dataset.

        A consumer that offers the dataset's own rows as the values of a
        reference — the spreadsheet's cross-sheet dropdown, a picker — must not
        do so for these: the value legitimately names something the dataset does
        not contain, and restricting the column would tell the person their
        correct value is wrong.
        """
        return {
            f.name
            for f in self._spec.fields
            if f.reference and f.reference_scope == "external"
        }

    @property
    def identifier_field(self: Self) -> str | None:
        """Field name used as the entity identifier (for indexing/node IDs).

        A field explicitly marked ``is_identifier`` in the spec wins. Absent a
        declared identifier, the convention is the first non-reference field in
        the entity definition. This value is consumed for index keys and node
        IDs; display labels are handled separately by derive_label / get_label.

        The rule itself lives in :func:`~metaseed.specs.schema.identifying_field`,
        so the advisory that reports a weak identifier and the comparator that
        decides whether a new version re-keys data cannot disagree with what a
        dataset is actually keyed by.
        """
        field = identifying_field(self._spec.fields)
        return field.name if field else None

    def field_info(self: Self, field_name: str) -> dict[str, Any]:
        """Get detailed information about a field.

        Args:
            field_name: Name of the field.

        Returns:
            The field's ``FieldSpec.describe()``.

        Raises:
            KeyError: If field not found.
        """
        for f in self._spec.fields:
            if f.name == field_name:
                return f.describe()
        raise KeyError(f"Field '{field_name}' not found in {self._name}")

    def get_label(self: Self, instance: BaseModel | dict[str, Any]) -> str:
        """Get a human-readable label for an entity instance.

        Delegates to :func:`metaseed.repositories.helpers.derive_label`: a
        field marked ``is_label`` in the spec wins, otherwise the first field
        by convention. (An earlier version of this docstring described a
        title/name/identifier preference order that the code has not
        implemented since the delegation.)

        Args:
            instance: Entity instance (Pydantic model or dict).

        Returns:
            Human-readable label string.
        """
        from metaseed.repositories.helpers import derive_label

        if hasattr(instance, "model_dump"):
            data = instance.model_dump()
        elif isinstance(instance, dict):
            data = instance
        else:
            return f"{self._name}"

        return derive_label(self._name, data, spec=self._spec)

    def _converted(self: Self, values: dict[str, Any]) -> dict[str, Any]:
        """``values`` with each one its scalar field accepts converted to its type (#851).

        A permissive write keeps every value, but a value its field accepts is
        stored as the validated path stores it: a date as a ``date``, ``"3"``
        in an integer field as ``3``. A value the field does not accept is kept
        as typed, for validation to report.
        """
        adapters = self._scalar_field_adapters()
        converted = dict(values)
        for name, value in values.items():
            adapter = adapters.get(name)
            if adapter is None or value is None:
                continue
            # A value the field does not accept is kept as typed.
            with suppress(PydanticValidationError):
                converted[name] = adapter.validate_python(value)
        return converted

    def _scalar_field_adapters(self: Self) -> dict[str, TypeAdapter[Any]]:
        """A validator per date, number and boolean field: the model's own field type."""
        if self._scalar_adapters is None:
            typed = {
                field.name
                for field in self._spec.fields
                if field.type in _CONVERTED_TYPES
            }
            self._scalar_adapters = {
                name: TypeAdapter(
                    Annotated[info.annotation, *info.metadata]
                    if info.metadata
                    else info.annotation
                )
                for name, info in self._model.model_fields.items()
                if name in typed
            }
        return self._scalar_adapters

    def create(self: Self, skip_validation: bool = False, **kwargs: Any) -> BaseModel:
        """Create an instance of this entity.

        Args:
            skip_validation: If True, skip Pydantic validation. Use this for
                progressive editing where entities are saved with incomplete data.
            **kwargs: Field values for the entity.

        Returns:
            New entity instance.

        Note:
            The input is left as it was: nested dicts are read, not replaced by
            the models built from them (#833).

            Ontology terms are NOT checked at construction — that check cost
            one network request per entity and was deliberately moved to the
            validation pass. Use :meth:`validate_ontology_terms` (or dataset
            validation) to check them.

            When skip_validation=True, the instance is created without type
            checking. Call validate_entity() separately to check for issues.

        Example:
            >>> inv = profile.Investigation.create(
            ...     unique_id="INV-001",
            ...     title="My Investigation",
            ... )

            >>> # Create draft with incomplete data
            >>> draft = profile.Investigation.create(
            ...     skip_validation=True,
            ...     title="Work in progress",
            ... )
        """
        if skip_validation:
            # Skipping validation must also skip the ontology check: it resolves
            # terms against OLS over the network, so running it here made every
            # draft creation do live I/O (and made loading an example with many
            # ontology_term fields issue one request per entity).
            return self._model.model_construct(**self._converted(kwargs))

        # Deliberately no ontology check here. ``validate_ontology_terms``
        # resolves each term against OLS over the network, so running it as a
        # side effect of construction meant one request per entity every time a
        # dataset was loaded from disk or an example was materialised. It stays
        # available as an explicit call (see the MCP ontology tools) and as part
        # of validation, where the cost is expected.
        return self._model(**kwargs)
