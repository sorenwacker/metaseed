"""Model factory for generating Pydantic models from specs.

This module provides the core functionality to dynamically create Pydantic
models from YAML specifications.
"""

from __future__ import annotations

import contextlib
import datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal, Self

from pydantic import (
    AnyUrl,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    create_model,
    model_validator,
)

from metaseed.models.types import OntologyTerm
from metaseed.specs.schema import PRIMITIVE_TYPES, EntitySpec, FieldSpec, FieldType
from metaseed.specs.taxon import is_taxon_field, read_taxon

if TYPE_CHECKING:
    from collections.abc import Callable


class ModelContext:
    """Context for model resolution during deserialization.

    Encapsulates the profile context and model registry used when
    resolving nested entity types during model creation and validation.

    Attributes:
        profile: Current profile name (e.g., "miappe", "isa").
        version: Current profile version (e.g., "1.1").
    """

    def __init__(self, profile: str = "miappe", version: str = "1.2") -> None:
        """Initialize the model context.

        Args:
            profile: Profile name.
            version: Profile version.
        """
        self._profile = profile
        self._version = version
        self._models: dict[str, type[BaseModel]] = {}
        self._loader: Callable[[str, str, str], type[BaseModel]] | None = None

    @property
    def profile(self: Self) -> str:
        """Current profile name."""
        return self._profile

    @property
    def version(self: Self) -> str:
        """Current profile version."""
        return self._version

    def set_context(self: Self, profile: str, version: str) -> None:
        """Set the current profile context.

        Args:
            profile: Profile name.
            version: Profile version.
        """
        self._profile = profile
        self._version = version

    def set_loader(
        self: Self, loader: Callable[[str, str, str], type[BaseModel]]
    ) -> None:
        """Set the model loader function.

        Args:
            loader: Function to load models on demand. Takes (name, version, profile).
        """
        self._loader = loader

    def register(
        self: Self,
        name: str,
        model: type[BaseModel],
        profile: str,
        version: str,
    ) -> None:
        """Register a model for nested entity resolution.

        Always under an explicit profile and version: the current context is
        whatever was set last in the process (#678).

        Args:
            name: Model name.
            model: Model class.
            profile: The profile the class was built for.
            version: The profile version the class was built for.
        """
        p, v = profile, version
        key = f"{p}:{v}:{name}"
        self._models[key] = model
        # The class carries its own identity: nested-entity resolution at
        # validation time must not depend on whatever profile was set LAST in
        # this process — that made a second facade hijack the first's models.
        model.__model_key__ = (p, v)  # type: ignore[attr-defined]

    def get(self: Self, name: str) -> type[BaseModel] | None:
        """Get a registered model by name using current profile context.

        If the model is not in the registry but a loader is available,
        attempt to load it on demand.

        Args:
            name: Model name.

        Returns:
            Model class or None if not found.
        """
        return self.get_in(self._profile, self._version, name)

    def peek(
        self: Self, profile: str, version: str, name: str
    ) -> type[BaseModel] | None:
        """The cached model under an explicit key, WITHOUT the loader.

        ``get_model`` is the loader, so a lookup that may trigger the loader
        cannot be used from inside it — that recursion is why this exists.
        """
        return self._models.get(f"{profile}:{version}:{name}")

    def get_in(
        self: Self, profile: str, version: str, name: str
    ) -> type[BaseModel] | None:
        """Get a registered model under an EXPLICIT profile and version.

        The resolution a generated class performs for its nested entities:
        keyed by the class's own ``__model_key__``, never by the mutable
        current context, so validating profile A's data while profile B was
        set last still resolves A's models.
        """
        model = self.peek(profile, version, name)

        if model is None and self._loader is not None:
            # The loader (get_model) signals an unresolvable entity with
            # SpecLoadError, not KeyError/LookupError; suppress it so an
            # unknown name returns None per the contract.
            from metaseed.specs.loader import SpecLoadError

            with contextlib.suppress(SpecLoadError):
                model = self._loader(name, version, profile)

        return model


# Global context instance - required for model validation which happens
# at deserialization time and needs access to the context
_global_context = ModelContext()


def get_global_context() -> ModelContext:
    """Get the global model context.

    Returns:
        The global ModelContext instance.
    """
    return _global_context


def set_model_loader(loader: Callable[[str, str, str], type[BaseModel]]) -> None:
    """Set the model loader function for lazy loading nested entities.

    Args:
        loader: Function to load models on demand. Takes (name, version, profile).
    """
    _global_context.set_loader(loader)


def set_model_context(profile: str, version: str) -> None:
    """Set the current profile context for nested entity resolution.

    Args:
        profile: Profile name.
        version: Profile version.
    """
    _global_context.set_context(profile, version)


def register_model(
    name: str, model: type[BaseModel], profile: str, version: str
) -> None:
    """Register a model for nested entity resolution.

    Args:
        name: Model name.
        model: Model class.
        profile: The profile the class was built for.
        version: The profile version the class was built for.
    """
    _global_context.register(name, model, profile, version)


def get_registered_model(name: str) -> type[BaseModel] | None:
    """Get a registered model by name using current profile context.

    Args:
        name: Model name.

    Returns:
        Model class or None if not found.
    """
    return _global_context.get(name)


def _coerce_string_to_entity(
    value: str, model_class: type[BaseModel]
) -> BaseModel | str:
    """Coerce a string value to an entity model if appropriate.

    Only coerces when the target model has a simple primary field pattern:
    - OntologyAnnotation-like: has "term" field -> {"term": "value"}
    - Comment-like: has "value" field -> {"value": "value"}

    Does NOT coerce when the model has complex required fields (like study_id),
    as these are likely string references that should remain as strings.

    Args:
        value: String value to potentially coerce.
        model_class: Target model class.

    Returns:
        Model instance if coercion is appropriate, original string otherwise.
    """
    model_fields = model_class.model_fields

    # Only coerce if the model has a simple primary field pattern
    # These are annotation-like entities where a single string makes sense
    simple_primary_fields = ["term", "value", "text"]

    for field_name in simple_primary_fields:
        if field_name in model_fields:
            # Ask the spec: the model no longer marks anything Pydantic-required,
            # so is_required() would report none and coerce far more than intended.
            required_fields = [
                name
                for name in getattr(model_class, "__spec_required__", ())
                if name in model_fields
            ]
            if len(required_fields) <= 1:
                try:
                    return model_class.model_validate({field_name: value})
                except (ValueError, TypeError):
                    # If validation fails, keep as string
                    return value

    # Don't coerce - likely a string reference (e.g., derives_from: ["source_name"])
    return value


class EntityBaseModel(BaseModel):
    """Base model for all generated profile entities.

    Used as the base for every dynamically generated model regardless of
    profile (MIAPPE, ISA, DiSSCo, Darwin Core, ENA, PRIDE, etc.). Provides
    validation on assignment, JSON serialization mode, and automatic nested
    entity deserialization.
    """

    model_config = ConfigDict(
        validate_assignment=True,
        extra="forbid",
    )

    @classmethod
    def spec_required_fields(cls) -> tuple[str, ...]:
        """Return the field names this entity's profile marks required.

        A required field is not enforced when the entity is built -- metadata
        arrives a piece at a time, and refusing the whole entity would discard
        the values that are known. ``RequiredFieldsRule`` reports the missing
        ones at validation time, and this is where that list comes from.

        Returns:
            The required field names, empty when the profile declares none.
        """
        return getattr(cls, "__spec_required__", ())

    @classmethod
    def model_json_schema(cls, *args: Any, **kwargs: Any) -> dict[str, Any]:
        """Return the JSON Schema, still declaring the profile's required fields.

        Construction does not enforce required, so Pydantic would describe every
        field as nullable with no required list -- a description that contradicts
        the profile. Consumers decide for themselves what to do about a required
        field; they cannot do that if we stop telling them which ones there are.
        """
        schema: dict[str, Any] = super().model_json_schema(*args, **kwargs)
        properties = schema.get("properties", {})
        required = [name for name in cls.spec_required_fields() if name in properties]
        if not required:
            return schema

        for name in required:
            prop = properties[name]
            # Undo the "or null" the permissive field carries, so the type reads
            # as the profile declares it rather than as the storage allows.
            branches = [b for b in prop.get("anyOf", []) if b.get("type") != "null"]
            if len(branches) == 1:
                title = prop.get("title")
                properties[name] = {
                    **branches[0],
                    **({"title": title} if title else {}),
                }
            properties[name].pop("default", None)

        schema["required"] = required
        return schema

    @model_validator(mode="before")
    @classmethod
    def _convert_nested_entities(cls, data: Any) -> Any:
        """Convert nested dicts to their proper model types.

        Also handles type coercion for common cases:
        - Strings in list[OntologyAnnotation] are coerced to {"term": string}
        - This allows simplified example data like roles: ["principal investigator"]
          to work with schemas expecting list[OntologyAnnotation]
        """
        if not isinstance(data, dict):
            return data
        # A copy: the models built below replaced the caller's own nested
        # dicts, so a caller reusing its input found models in it (#833).
        data = dict(data)

        entity_fields = getattr(cls, "__entity_fields__", {})
        bound_key = getattr(cls, "__model_key__", None)

        for field_name, entity_type in entity_fields.items():
            if field_name not in data:
                continue

            value = data[field_name]
            # Resolved under the CLASS's own profile:version when it carries
            # one — the ambient context is whatever was set last anywhere in
            # the process, which is the wrong answer whenever two profiles
            # coexist (MCP and the UI share a process, and profiles share
            # entity names).
            if bound_key is not None:
                model_class = _global_context.get_in(
                    bound_key[0], bound_key[1], entity_type
                )
            else:
                model_class = get_registered_model(entity_type)

            if model_class is None:
                continue

            if isinstance(value, list):
                converted: list[Any] = []
                for item in value:
                    if isinstance(item, dict):
                        converted.append(model_class.model_validate(item))
                    elif isinstance(item, str):
                        # Coerce strings to objects for OntologyAnnotation-like entities
                        # These typically have a "term" field as the primary identifier
                        converted.append(_coerce_string_to_entity(item, model_class))
                    else:
                        converted.append(item)
                data[field_name] = converted
            elif isinstance(value, dict):
                data[field_name] = model_class.model_validate(value)
            elif isinstance(value, str):
                # Coerce single string to entity
                data[field_name] = _coerce_string_to_entity(value, model_class)

        return data


TYPE_MAP: dict[FieldType, Any] = {
    FieldType.STRING: str,
    FieldType.INTEGER: int,
    FieldType.FLOAT: float,
    FieldType.BOOLEAN: bool,
    FieldType.DATE: datetime.date,
    FieldType.DATETIME: datetime.datetime,
    FieldType.URI: AnyUrl,
    FieldType.ONTOLOGY_TERM: OntologyTerm,
    FieldType.LIST: list,
    FieldType.ENTITY: Any,
}


def _build_field_type(field: FieldSpec) -> Any:
    """Build the Python type for a field spec.

    Returns ``Any`` rather than ``type`` because the result may be a typing
    special form (``list[...]``, an optional, a nested model union) that is not a
    plain class.

    Args:
        field: Field specification.

    Returns:
        The annotation to use for the field.
    """
    base_type = TYPE_MAP.get(field.type, str)

    if field.type == FieldType.LIST:
        return list[Any]

    if field.type == FieldType.ENTITY:
        return Any

    return base_type


def _build_field_constraints(field: FieldSpec) -> dict[str, Any]:
    """Build Field constraints from spec constraints.

    Args:
        field: Field specification.

    Returns:
        Dict of Field parameter kwargs.
    """
    kwargs: dict[str, Any] = {}

    if field.description:
        kwargs["description"] = field.description

    constraints = field.constraints
    if constraints is None:
        return kwargs

    # Pydantic cannot apply a regex to AnyUrl; the validation engine enforces a
    # uri pattern instead (engine._uri_pattern_rules). A list's pattern is its
    # items' (see _create_field_definition).
    if constraints.pattern and field.type not in (FieldType.URI, FieldType.LIST):
        kwargs["pattern"] = constraints.pattern
    if constraints.min_length is not None:
        kwargs["min_length"] = constraints.min_length
    if constraints.max_length is not None:
        kwargs["max_length"] = constraints.max_length

    if constraints.minimum is not None:
        kwargs["ge"] = constraints.minimum
    if constraints.maximum is not None:
        kwargs["le"] = constraints.maximum

    # List cardinality. Pydantic v2 validates collection length via
    # min_length/max_length; only apply for list fields so string length
    # constraints above are not clobbered.
    if field.type == FieldType.LIST:
        if constraints.min_items is not None:
            kwargs["min_length"] = constraints.min_items
        if constraints.max_items is not None:
            kwargs["max_length"] = constraints.max_items

    return kwargs


def _build_enum_type(enum_values: list[str]) -> Any:
    """Build a Literal type from enum values.

    Args:
        enum_values: List of allowed string values.

    Returns:
        A Literal special form constraining values to the given list. Typed as
        ``Any`` because a dynamically built ``Literal`` is not a ``type``.
    """
    return Literal[tuple(enum_values)]


def _create_field_definition(field: FieldSpec) -> tuple[Any, Any]:
    """Create a Pydantic field definition tuple.

    Args:
        field: Field specification.

    Returns:
        Tuple of (type, default) for pydantic.create_model. The type element is
        typed as ``Any`` because it may be a dynamically built ``Literal`` or
        ``Optional`` special form rather than a concrete ``type``.
    """
    python_type: Any = _build_field_type(field)
    constraints = _build_field_constraints(field)

    # ``enum_values`` is non-None exactly when an enum constraint is present;
    # using it as the truthiness guard narrows ``Constraints | None`` for the
    # attribute accesses below.
    enum_values = field.constraints.enum if field.constraints else None

    if field.type == FieldType.LIST:
        if enum_values:
            # The element is a dynamically built Literal special form, which
            # cannot be expressed as a static type subscript.
            python_type = list[_build_enum_type(enum_values)]  # type: ignore[misc]
        elif field.constraints and field.constraints.pattern:
            # Each item matches the pattern; FieldSpec admits one only on a
            # list of strings.
            item = Annotated[str, Field(pattern=field.constraints.pattern)]
            python_type = list[item]
        constraints["default_factory"] = list
        return (python_type, Field(**constraints))

    if enum_values:
        python_type = _build_enum_type(enum_values)
    elif is_taxon_field(field):
        python_type = Annotated[str, BeforeValidator(read_taxon)]

    # The ENTITY branch that stood here was byte-identical to this, so it
    # decided nothing; an entity field is optional and annotated like the rest.
    annotated_type = (
        Annotated[python_type, Field(**constraints)] if constraints else python_type
    )

    return (annotated_type | None, None)


def create_model_from_spec(spec: EntitySpec) -> type[BaseModel]:
    """Create a Pydantic model from an entity specification.

    The class is not registered for nested-entity resolution; ``get_model``
    and ``ProfileFacade`` register the classes they build (#678).

    Args:
        spec: Entity specification defining the model structure.

    Returns:
        Dynamically created Pydantic model class.

    Example:
        >>> from metaseed.specs import SpecLoader
        >>> loader = SpecLoader()
        >>> spec = loader.load_entity("investigation", "1.1")
        >>> Investigation = create_model_from_spec(spec)
        >>> inv = Investigation(unique_id="INV1", title="My Investigation")
        >>> inv.studies.append(study)  # Standard Python list operations
    """
    field_definitions: dict[str, Any] = {}
    entity_fields: dict[str, str] = {}

    for field in spec.fields:
        field_definitions[field.name] = _create_field_definition(field)

        if field.type == FieldType.LIST and field.items:
            if field.items not in PRIMITIVE_TYPES:
                entity_fields[field.name] = field.items
        elif field.type == FieldType.ENTITY and field.items:
            entity_fields[field.name] = field.items

    model = create_model(
        spec.name,
        __base__=EntityBaseModel,
        **field_definitions,
    )

    model.__entity_fields__ = entity_fields  # type: ignore[attr-defined]
    # The spec's required list, kept because the model no longer expresses it:
    # required drives validation reporting, not construction. Anything that
    # needs to know which fields a profile calls required must read this rather
    # than ask Pydantic, which now answers "none".
    model.__spec_required__ = tuple(  # type: ignore[attr-defined]
        field.name for field in spec.fields if field.required
    )
    # Not registered here: this builder does not know whose class it built.
    # Registered under the last profile set in the process, a validator's class
    # replaced another profile's entity of the same name (#678). get_model and
    # the facade register under the profile and version they were asked for.
    return model
