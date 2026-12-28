"""``EntityType``: one entity type of a facade's profile, for interactive use (ADR 008).

``m.Investigation`` is an ``EntityType``. It documents the type's fields,
prints example code, builds validated models and stores records in the
facade's client. Everything it reads comes from the client: the schema
(``get_entity_schema``), the model (``get_model``) and the type's spec (one
copy of ``profile_spec`` per facade).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Self

from metaseed.specs.schema import FieldSpec, FieldType

if TYPE_CHECKING:
    from pydantic import BaseModel

    from metaseed.api import EntitySchema, MetaseedClient
    from metaseed.specs.schema import EntityDefSpec

__all__ = ["EntityType", "validate_ontology_term"]

logger = logging.getLogger(__name__)

_DESCRIPTION_WIDTH = 70
"""Characters of a field description the help shows before cutting it."""


def validate_ontology_term(term_id: str) -> tuple[bool, str | None]:
    """Validate an ontology term exists in OLS4, in any ontology.

    Kept for callers that hold a term and no field: the exported public API and
    the MCP tools. Where a :class:`~metaseed.specs.schema.FieldSpec` is at hand,
    :func:`metaseed.services.term_check.check_term` is the better question — it
    reads the ontologies the field names, and distinguishes "wrong" from "could
    not be checked".

    Asks the configured term sources — local vocabularies first, then OLS —
    rather than OLS alone. Anything that could not be established, a network
    failure or an ontology no source carries, is treated as valid rather than
    blocking work on an answer nobody could give.

    Args:
        term_id: Ontology term ID (e.g., "PATO:0000001", "GO:0008150").

    Returns:
        Tuple of (is_valid, warning_message). Warning is None if valid.
    """
    from metaseed.services.term_check import check_term
    from metaseed.services.terms import get_term_source

    verdict = check_term(term_id, None, get_term_source())
    return (not verdict.is_problem, verdict.message if verdict.is_problem else None)


class EntityType:
    """One entity type of a profile: its fields, help, examples and creation.

    Example:
        >>> m = miappe("1.2")
        >>> m.Investigation.help()
        >>> inv = m.Investigation(unique_id="INV-001", title="My Investigation")
    """

    def __init__(
        self: Self, client: MetaseedClient, name: str, spec: EntityDefSpec
    ) -> None:
        """Describe ``name`` of ``client``'s profile.

        Args:
            client: The client of the facade; records are stored in it.
            name: The entity type's name, as the profile spells it.
            spec: The type's definition, from the facade's copy of the
                client's ``profile_spec``.
        """
        self._client = client
        self._name = name
        self._spec = spec
        self._schema: EntitySchema = client.get_entity_schema(name)
        # Shown by Jupyter's ``m.Investigation?``.
        self.__doc__ = self._build_docstring()

    @property
    def name(self: Self) -> str:
        """Entity name."""
        return self._name

    @property
    def model(self: Self) -> type[BaseModel]:
        """The generated Pydantic model for this entity type."""
        model: type[BaseModel] = self._client.get_model(self._name)
        return model

    @property
    def description(self: Self) -> str:
        """Entity description from spec."""
        return self._schema.description

    @property
    def ontology_term(self: Self) -> str | None:
        """Ontology term for this entity."""
        return self._schema.ontology_term

    @property
    def required_fields(self: Self) -> list[str]:
        """List of required field names."""
        return list(self._schema.required_fields)

    @property
    def optional_fields(self: Self) -> list[str]:
        """List of optional field names."""
        return list(self._schema.optional_fields)

    @property
    def all_fields(self: Self) -> list[str]:
        """List of all field names."""
        return list(self._schema.all_field_names)

    @property
    def nested_fields(self: Self) -> dict[str, str]:
        """Fields that contain nested entities. Returns {field_name: entity_type}."""
        return dict(self._schema.nested_fields)

    @property
    def child_fields(self: Self) -> dict[str, str]:
        """The nested fields that contain their entities {field_name: entity_type}."""
        return dict(self._schema.child_fields)

    @property
    def reference_fields(self: Self) -> dict[str, tuple[str, str]]:
        """Fields that reference other entities by ID {field: (entity, target_field)}."""
        return dict(self._schema.reference_fields)

    @property
    def identifier_field(self: Self) -> str | None:
        """The field that identifies an entity of this type."""
        return self._schema.identifier_field

    @property
    def fields_by_tier(self: Self) -> dict[str, list[str]]:
        """Field names grouped into required / recommended / optional (#98).

        A completeness indicator can read this instead of hard-coding per-profile
        field lists. ``required`` remains the validation source of truth: any
        field with ``required: true`` lands in ``required`` (as does a field
        whose advisory ``tier`` is ``"required"``). Otherwise the advisory
        ``tier`` decides, defaulting to ``optional``.
        """
        tiers: dict[str, list[str]] = {
            "required": [],
            "recommended": [],
            "optional": [],
        }
        for f in self._spec.fields:
            if f.required or f.tier == "required":
                tiers["required"].append(f.name)
            elif f.tier == "recommended":
                tiers["recommended"].append(f.name)
            else:
                tiers["optional"].append(f.name)
        return tiers

    @property
    def example_data(self: Self) -> dict[str, Any]:
        """Example values for this entity from the spec.

        Returns:
            Dictionary of field names to example values.
            Empty dict if no example defined.
        """
        return dict(self._spec.example or {})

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
        """A human-readable label for an instance, as the tree labels a record.

        Args:
            instance: Entity instance (Pydantic model or dict).

        Returns:
            Human-readable label string.
        """
        data = instance.model_dump() if hasattr(instance, "model_dump") else instance
        return self._client.label_of(self._name, data)

    def help(self: Self) -> None:
        """Print detailed help for this entity."""
        print(self.help_text())  # noqa: T201 - interactive help: printing is its output

    def help_text(self: Self) -> str:
        """Detailed help for this entity: description, ontology term, fields."""
        version = f"{self._client.profile} v{self._client.version}"
        lines = [f"\n{'=' * 60}", f"{self._name} ({version})"]
        lines.append("=" * 60)
        if self._spec.description:
            lines.append(f"\n{self._spec.description}")
        if self._spec.ontology_term:
            lines.append(f"\nOntology: {self._spec.ontology_term}")
        lines.append(f"\n--- Required Fields ({len(self.required_fields)}) ---")
        for f in self._spec.fields:
            if f.required:
                lines.extend(self._field_lines(f))
        lines.append(f"\n--- Optional Fields ({len(self.optional_fields)}) ---")
        for f in self._spec.fields:
            if not f.required:
                lines.extend(self._field_lines(f))
        lines.append("")
        return "\n".join(lines)

    @staticmethod
    def _field_lines(f: FieldSpec) -> list[str]:
        """One field's help: name and type, then its description, shortened."""
        type_str = f.type.value
        if f.items:
            type_str = f"list[{f.items}]" if f.type == FieldType.LIST else f.items

        req = "*" if f.required else " "
        lines = [f"  {req} {f.name}: {type_str}"]
        if f.description:
            desc = (
                f.description[:_DESCRIPTION_WIDTH] + "..."
                if len(f.description) > _DESCRIPTION_WIDTH
                else f.description
            )
            lines.append(f"      {desc}")
        return lines

    def example(self: Self) -> None:
        """Print example code for creating this entity."""
        print(self.example_text())  # noqa: T201 - interactive help: printing is its output

    def example_text(self: Self) -> str:
        """Example code creating this entity, from the spec's example values."""
        lines = [
            f"\n# Create a {self._name}",
            f"{self._name} = profile.{self._name}",
            "",
        ]

        spec_example = self._spec.example or {}

        # Build example with required fields
        args = []
        for f in self._spec.fields:
            if f.required:
                if f.name in spec_example:
                    val = spec_example[f.name]
                    if isinstance(val, str):
                        args.append(f'{f.name}="{val}"')
                    else:
                        args.append(f"{f.name}={val}")
                elif f.type == FieldType.STRING:
                    args.append(f'{f.name}="..."')
                elif f.type == FieldType.INTEGER:
                    args.append(f"{f.name}=0")
                elif f.type == FieldType.FLOAT:
                    args.append(f"{f.name}=0.0")
                elif f.type == FieldType.BOOLEAN:
                    args.append(f"{f.name}=True")
                elif f.type == FieldType.DATE:
                    args.append(f"{f.name}=datetime.date.today()")
                elif f.type == FieldType.LIST:
                    args.append(f"{f.name}=[]")
                else:
                    args.append(f'{f.name}="..."')

        args_str = ",\n    ".join(args)
        lines.extend([f"instance = {self._name}.create(", f"    {args_str}", ")"])
        return "\n".join(lines)

    def validate_ontology_terms(
        self: Self, data: dict[str, Any] | BaseModel, warn: bool = True
    ) -> list[str]:
        """Validate ontology term fields in entity data.

        Checks each value against the ontologies its field names, not merely
        that the term exists somewhere: a field declaring ``ontologies: ["to"]``
        does not accept a phenotype term (issue #215).

        A value that could not be checked — an OLS outage, or a label rather
        than an identifier — is not reported. It is not a fault in the data,
        and someone else's downtime must not fill a researcher's screen with
        errors.

        Args:
            data: Entity data as dict or Pydantic model.
            warn: If True, log warnings for invalid terms.

        Returns:
            List of warning messages for invalid terms.
        """
        warnings: list[str] = []

        if hasattr(data, "model_dump"):
            data = data.model_dump(exclude_none=True)
        elif not isinstance(data, dict):
            return warnings

        from metaseed.services.term_check import check_entity_terms
        from metaseed.services.terms import get_term_source

        for field_name, verdict in check_entity_terms(
            self._spec.fields, data, get_term_source()
        ).items():
            if not verdict.is_problem or not verdict.message:
                continue
            full_warning = f"{self._name}.{field_name}: {verdict.message}"
            warnings.append(full_warning)
            if warn:
                logger.warning(full_warning)

        return warnings

    def create(self: Self, **values: Any) -> BaseModel:
        """A validated instance of this entity type, stored nowhere.

        Ontology terms are not checked here: that is one network request per
        value, and it belongs to validation. Use :meth:`validate_ontology_terms`
        or ``m.client.validate()``.

        Args:
            **values: Field values for the entity.

        Returns:
            The model instance.

        Raises:
            metaseed.api.ValidationError: If the model refuses a value; its
                ``errors`` name each field.

        Example:
            >>> inv = m.Investigation.create(unique_id="INV-001", title="My Study")
        """
        return self.model.model_validate(self._client.check_data(self._name, values))

    def __call__(self: Self, **values: Any) -> BaseModel:
        """Store a record of this type in the facade's client and return it.

        Args:
            **values: Field values for the entity.

        Returns:
            The stored record, as a model instance.

        Raises:
            metaseed.api.ValidationError: If the model refuses a value.

        Example:
            >>> inv = m.Investigation(unique_id="INV-001", title="My Investigation")
            >>> m.client.get_tree()  # inv is stored
        """
        entity = self._client.create_entity(self._name, values)
        return self.model.model_validate(dict(entity.data))

    def __repr__(self: Self) -> str:
        return f"<{self._name}: {len(self.required_fields)} required, {len(self.optional_fields)} optional fields>"

    def _build_docstring(self: Self) -> str:
        """Build a docstring with field information for Jupyter ? support."""
        lines = [
            f"{self._name} ({self._client.profile} v{self._client.version})",
            "",
            self._spec.description or "",
            "",
        ]

        if self._spec.ontology_term:
            lines.append(f"Ontology: {self._spec.ontology_term}")
            lines.append("")

        required = [f for f in self._spec.fields if f.required]
        if required:
            lines.append("Required Fields:")
            lines.extend(
                f"    {field.name}: {self._format_field_type(field)}"
                for field in required
            )
            lines.append("")

        optional = [f for f in self._spec.fields if not f.required]
        if optional:
            lines.append("Optional Fields:")
            lines.extend(
                f"    {field.name}: {self._format_field_type(field)}"
                for field in optional
            )
            lines.append("")

        lines.append("Usage:")
        lines.append(f"    inv = m.{self._name}(field=value, ...)")
        lines.append(f"    m.{self._name}.help()  # Detailed field info")

        return "\n".join(lines)

    @staticmethod
    def _format_field_type(field: FieldSpec) -> str:
        """Format field type for display."""
        if field.type == FieldType.LIST:
            return f"list[{field.items or 'any'}]"
        if field.type == FieldType.ENTITY:
            return field.items or "entity"
        return field.type.value
