"""Public API schema types for metaseed.

This module provides clean domain objects for schema introspection.
These types provide a stable public interface that is decoupled from
internal implementation details.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


def _no_fields() -> Mapping[str, Any]:
    return MappingProxyType({})


@dataclass(frozen=True, slots=True)
class FieldInfo:
    """Information about a single field in an entity schema.

    Provides a clean, immutable representation of field metadata
    for schema introspection.

    Attributes:
        name: Field name (snake_case).
        type: Field type (e.g., "string", "integer", "list").
        required: Whether the field is required.
        description: Human-readable description.
        ontology_term: Optional ontology term reference.
        items: For list/entity types, the type of items.
        constraints: Optional validation constraints dict.
        allowed_values: Optional values a valid record may hold, the field's
            ``constraints.enum`` (#776).
        example: Optional illustrative value (#98).
        options: Optional suggested values, offered and not enforced (#98, #776).
        unit: Optional expected unit (#98).
        label: Optional human-readable label distinct from ``name`` (#98).
        tier: Optional advisory completeness tier
            ("required"/"recommended"/"optional") (#98).
        codename: Optional short name used in exports.
        reference: Optional ``Entity.field`` this field refers to.
        ontologies: Optional ontologies a term in this field is looked up in.
        within: Optional term a value must descend from.

    The keys are those of ``FieldSpec.describe()`` (#750).
    """

    name: str
    type: str
    required: bool
    description: str = ""
    ontology_term: str | None = None
    items: str | None = None
    constraints: dict[str, Any] | None = None
    allowed_values: list[str] | None = None
    example: str | int | float | bool | list[Any] | None = None
    options: list[str] | None = None
    unit: str | None = None
    label: str | None = None
    tier: str | None = None
    codename: str | None = None
    reference: str | None = None
    ontologies: list[str] | None = None
    within: str | None = None

    @property
    def display_label(self) -> str:
        """The field's name for people: its ``label``, else its name in words.

        ``unique_id`` reads *Unique id*. The form and the entity tables both
        show this, so a field is called the same everywhere.
        """
        if self.label:
            return self.label
        words = self.name.replace("_", " ").strip()
        return words[:1].upper() + words[1:]


@dataclass(frozen=True, slots=True)
class EntitySchema:
    """Schema information for an entity type.

    Provides a clean, immutable representation of entity schema
    for introspection and documentation.

    Attributes:
        name: Entity name (PascalCase).
        description: Human-readable description.
        ontology_term: Optional ontology term reference.
        fields: Tuple of field information objects.
        required_fields: Tuple of required field names.
        optional_fields: Tuple of optional field names.
        nested_fields: Read-only map of each field holding entities of another
            type (a list of them or exactly one) to that type.
        child_fields: Read-only map of the nested fields whose entities are
            this entity's children in the tree, to their type.
        reference_fields: Read-only map of each field that refers to another
            entity by identifier, to ``(entity type, its identifier field)``.
        identifier_field: The field that identifies an entity of this type,
            or ``None`` when the type declares none.
        external_reference_fields: The reference fields whose target may
            live outside the dataset (``reference_scope: external``): a
            picker or a spreadsheet dropdown does not restrict them to the
            dataset's own records.
    """

    name: str
    description: str
    ontology_term: str | None
    fields: tuple[FieldInfo, ...]
    required_fields: tuple[str, ...]
    optional_fields: tuple[str, ...]
    nested_fields: Mapping[str, str] = field(default_factory=_no_fields)
    child_fields: Mapping[str, str] = field(default_factory=_no_fields)
    reference_fields: Mapping[str, tuple[str, str]] = field(default_factory=_no_fields)
    identifier_field: str | None = None
    external_reference_fields: frozenset[str] = frozenset()

    @property
    def all_field_names(self) -> tuple[str, ...]:
        """Get all field names."""
        return tuple(f.name for f in self.fields)

    def field(self, name: str) -> FieldInfo:
        """The field called ``name``.

        Raises:
            KeyError: If the entity type has no such field.
        """
        for info in self.fields:
            if info.name == name:
                return info
        raise KeyError(name)

    def field_label(self, name: str) -> str:
        """The label a person reads for the field called ``name``.

        The field's ``display_label``, or ``name`` itself for a name this
        entity type does not hold, such as a validation rule's or a
        reference-linked child list's.
        """
        return self.field(name).display_label if name in self.all_field_names else name


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single validation issue.

    Attributes:
        field: Name of the field where the issue occurred (bare, e.g.
            ``"latitude"``).
        message: Human-readable error message.
        rule: Rule that triggered the issue.
        entity_id: Id of the entity instance the issue belongs to, when known.
            Lets a caller identify which instance is at fault without encoding it
            into ``field``.
        kind: What the issue claims — ``"value"`` (wrong now and later) or
            ``"completeness"`` (absent or insufficient, normal mid-entry). A
            consumer enforcing a specification blocks on the first and reports
            the second; the split was computed by the validators and then
            discarded here, so every API consumer saw everything as blocking.
    """

    field: str
    message: str
    rule: str
    entity_id: str | None = None
    kind: str = "value"


@dataclass(slots=True)
class ValidationResult:
    """Result of entity or dataset validation.

    Provides a structured representation of validation outcomes
    with helper methods for common checks.

    Attributes:
        valid: Whether validation passed: no issues. Warnings do not count.
        issues: List of validation issues (empty if valid).
        warnings: What could not be checked, such as an ontology term while
            its source was down (``kind == "not_checked"``). Not a fault in
            the data: an outage must not make a dataset invalid, and must not
            pass in silence either.
    """

    valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)

    @classmethod
    def success(cls, warnings: list[ValidationIssue] | None = None) -> ValidationResult:
        """Create a successful validation result.

        Args:
            warnings: What could not be checked.

        Returns:
            ValidationResult with valid=True.
        """
        return cls(valid=True, issues=[], warnings=warnings or [])

    @classmethod
    def failure(
        cls,
        issues: list[ValidationIssue],
        warnings: list[ValidationIssue] | None = None,
    ) -> ValidationResult:
        """Create a failed validation result.

        Args:
            issues: List of validation issues.
            warnings: What could not be checked.

        Returns:
            ValidationResult with valid=False.
        """
        return cls(valid=False, issues=issues, warnings=warnings or [])

    def __bool__(self) -> bool:
        """Return True if validation passed."""
        return self.valid

    @property
    def error_count(self) -> int:
        """Number of validation issues."""
        return len(self.issues)

    def get_field_errors(self, field: str) -> list[ValidationIssue]:
        """Get all issues for a specific field.

        Args:
            field: Field name to filter by.

        Returns:
            List of issues for the specified field.
        """
        return [issue for issue in self.issues if issue.field == field]
