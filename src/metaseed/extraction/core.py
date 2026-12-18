"""Core extraction context and orchestration logic.

This module provides the ExtractionContext class that manages state for
metadata extraction sessions, including profile selection, source files,
column mappings, and extracted entities.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Self, cast

import yaml
from pydantic import BaseModel

from metaseed.extraction.mapping import ColumnMapping, FieldMapping, suggest_mapping
from metaseed.extraction.parsers import ParsedContent, ParserRegistry
from metaseed.extraction.parsers.registry import create_default_registry
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import EntitySpec, FieldSpec, ProfileSpec
from metaseed.validators.engine import (
    ValidationEngine,
    create_engine_for_extracted_record,
)


class TypeConverter:
    """Converts values to appropriate types based on field specifications."""

    @staticmethod
    def convert(value: Any, field_type: str) -> Any:
        """Convert value to appropriate type.

        Args:
            value: Raw value to convert.
            field_type: Field type string (e.g., "string", "integer").

        Returns:
            Converted value or None if conversion fails.
        """
        if value is None or value == "":
            return None

        converters: dict[str, Callable[[Any], Any]] = {
            "string": str,
            "integer": TypeConverter._to_integer,
            "float": TypeConverter._to_float,
            "boolean": TypeConverter._to_boolean,
            "date": str,
            "datetime": str,
            "uri": str,
            "ontology_term": str,
            "list": TypeConverter._to_list,
        }

        converter = converters.get(field_type)
        if converter:
            return converter(value)
        return value

    @staticmethod
    def _to_integer(value: Any) -> int | None:
        # "3.0" is an integer written as a float; "1.7" is not one, and
        # truncating it stored a different value with nothing reported. A
        # whole number is read exactly: through float, one above 2**53 was
        # stored as a different number (#833).
        if isinstance(value, int):
            return int(value)
        if isinstance(value, float):
            return int(value) if value.is_integer() else None
        text = str(value).strip()
        try:
            return int(text)
        except ValueError:
            pass
        try:
            number = Decimal(text)
        except InvalidOperation:
            return None
        if not number.is_finite() or number != number.to_integral_value():
            return None
        return int(number)

    @staticmethod
    def _to_float(value: Any) -> float | None:
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _to_boolean(value: Any) -> bool | None:
        if isinstance(value, bool):
            return value
        # None for anything unrecognized, honouring convert()'s contract:
        # 'N/A' silently stored as False is data corruption, not a boolean.
        text = str(value).strip().lower()
        if text in ("true", "1", "yes"):
            return True
        if text in ("false", "0", "no"):
            return False
        return None

    @staticmethod
    def _to_list(value: Any) -> list[Any]:
        if isinstance(value, list):
            return value
        if isinstance(value, str) and value.startswith("["):
            try:
                return cast("list[Any]", json.loads(value))
            except json.JSONDecodeError:
                return [value]
        return [value] if value else []


class ValidationIssue(BaseModel):
    """A validation issue found in extracted data.

    This is a plain data record describing one problem with a field; it is not
    an exception and is never raised. Named to avoid implying it can be caught
    like ``pydantic.ValidationError``.

    Attributes:
        field: The field the issue is about. A profile rule spanning several
            fields names all of them, comma-separated.
        message: Human-readable description of the problem.
        value: The offending value, where the issue is about one field's value.
        rule: Name of the profile validation rule that produced the issue, or
            None for the required-field and field-constraint checks.
        kind: What the issue claims — ``"value"`` (something supplied is wrong,
            true now and later) or ``"completeness"`` (something is absent or
            insufficient, true of every dataset mid-entry). The split exists so
            a consumer can block on the first without blocking on the second;
            dropping it here silently upgraded every missing field to a
            blocking error (#review-260813).
    """

    field: str
    message: str
    value: Any = None
    rule: str | None = None
    kind: str = "value"


class ExtractionResult(BaseModel):
    """Result of extracting entities from a source."""

    entity: str
    instances: list[dict[str, Any]]
    errors: list[ValidationIssue] = []


class ExtractionContext:
    """Context for an extraction session.

    Holds state for extracting metadata from source files and mapping them
    to a profile schema.

    Attributes:
        profile: The loaded ProfileSpec.
        sources: List of parsed source files.
        mappings: Dictionary of entity name to column mappings.
        extracted: Dictionary of entity name to extracted instances.
    """

    def __init__(
        self: Self,
        profile: ProfileSpec,
        parser_registry: ParserRegistry | None = None,
    ) -> None:
        """Initialize extraction context.

        Args:
            profile: The profile spec to extract metadata for.
            parser_registry: Optional custom parser registry.
        """
        self.profile = profile
        self.sources: list[ParsedContent] = []
        self.mappings: dict[str, ColumnMapping] = {}
        self.extracted: dict[str, list[dict[str, Any]]] = {}
        self._parser_registry = parser_registry or create_default_registry()
        # One engine per entity, built on first use: validation runs per row and
        # the profile does not change for the life of the context.
        self._rule_engines: dict[str, ValidationEngine] = {}
        self._constraint_models: dict[str, type[BaseModel]] = {}

    @classmethod
    def from_profile(
        cls,
        profile_name: str,
        version: str,
        parser_registry: ParserRegistry | None = None,
    ) -> ExtractionContext:
        """Create context from profile name and version.

        Args:
            profile_name: Name of the profile (e.g., "miappe").
            version: Version of the profile (e.g., "1.1").
            parser_registry: Optional custom parser registry.

        Returns:
            ExtractionContext instance.
        """
        loader = SpecLoader(profile=profile_name)
        profile = loader.load_profile(version=version, profile=profile_name)
        return cls(profile=profile, parser_registry=parser_registry)

    def add_source(self: Self, path: Path) -> ParsedContent:
        """Parse and add a source file.

        Args:
            path: Path to the source file.

        Returns:
            The parsed content.

        Raises:
            ValueError: If no parser can handle the file.
        """
        content = self._parser_registry.parse(path)
        self.sources.append(content)
        return content

    def get_entity_spec(self: Self, entity_name: str) -> EntitySpec:
        """Get entity spec by name.

        Args:
            entity_name: Name of the entity.

        Returns:
            EntitySpec for the entity.

        Raises:
            KeyError: If entity not found.
        """
        return self.profile.get_entity(entity_name)

    def suggest_mapping(
        self: Self,
        source_index: int,
        entity_name: str,
        table_index: int = 0,
    ) -> list[FieldMapping]:
        """Suggest column mappings for an entity.

        Args:
            source_index: Index of the source in self.sources.
            entity_name: Name of the entity to map to.
            table_index: Index of the table within the source.

        Returns:
            List of suggested field mappings.
        """
        if source_index >= len(self.sources):
            raise IndexError(f"Source index {source_index} out of range")

        source = self.sources[source_index]
        if table_index >= len(source.tables):
            raise IndexError(f"Table index {table_index} out of range")

        table = source.tables[table_index]
        entity_spec = self.get_entity_spec(entity_name)

        return suggest_mapping(table.headers, entity_spec)

    def set_mapping(self: Self, entity_name: str, mapping: ColumnMapping) -> None:
        """Set column mapping for an entity.

        Args:
            entity_name: Name of the entity.
            mapping: The column mapping to use.
        """
        self.mappings[entity_name] = mapping

    def extract_entities(
        self: Self,
        source_index: int,
        entity_name: str,
        mapping: ColumnMapping | None = None,
        table_index: int = 0,
    ) -> ExtractionResult:
        """Extract entity instances from a source using mapping.

        Args:
            source_index: Index of the source in self.sources.
            entity_name: Name of the entity to extract.
            mapping: Column mapping to use. Uses stored mapping if None.
            table_index: Index of the table within the source.

        Returns:
            ExtractionResult with instances and any errors.

        Raises:
            IndexError: If the source or table index is out of range.
            ValueError: If no mapping is given or stored, or the mapping names
                a column the table does not have or a field the entity does
                not have (#807).
        """
        if source_index >= len(self.sources):
            raise IndexError(f"Source index {source_index} out of range")

        source = self.sources[source_index]
        if table_index >= len(source.tables):
            raise IndexError(f"Table index {table_index} out of range")

        if mapping is None:
            mapping = self.mappings.get(entity_name)
            if mapping is None:
                raise ValueError(f"No mapping set for entity {entity_name}")

        table = source.tables[table_index]
        entity_spec = self.get_entity_spec(entity_name)
        resolved = _resolve_mapping(mapping, table.headers, entity_spec)
        instances: list[dict[str, Any]] = []
        errors: list[ValidationIssue] = []

        for row_idx, row in enumerate(table.rows):
            row_dict = dict(zip(table.headers, row, strict=False))
            instance = self._extract_row(row_dict, resolved, row_idx, errors)
            if instance:
                instances.append(instance)

        # Store extracted instances
        if entity_name not in self.extracted:
            self.extracted[entity_name] = []
        self.extracted[entity_name].extend(instances)

        return ExtractionResult(
            entity=entity_name,
            instances=instances,
            errors=errors,
        )

    def _extract_row(
        self: Self,
        row: dict[str, Any],
        resolved: list[tuple[FieldMapping, FieldSpec]],
        row_idx: int,
        errors: list[ValidationIssue],
    ) -> dict[str, Any] | None:
        """Extract a single row to entity instance.

        Args:
            row: Row data as column->value dict.
            resolved: Each field mapping with the field it fills, from
                :func:`_resolve_mapping`.
            row_idx: Row index for error reporting.
            errors: List to append errors to.

        Returns:
            Extracted instance dict or None if extraction failed.
        """
        instance: dict[str, Any] = {}

        for field_mapping, field_spec in resolved:
            if field_mapping.source_column:
                value = row.get(field_mapping.source_column)
            elif field_mapping.default_value is not None:
                value = field_mapping.default_value
            else:
                value = None

            # Convert value based on field type
            converted = self._convert_value(value, field_spec)
            if converted is not None:
                instance[field_spec.name] = converted
            elif value:
                # Reported whether or not the field is required: an optional
                # field's unconvertible value was dropped without a word, so
                # the user's data vanished and nothing said why.
                errors.append(
                    ValidationIssue(
                        field=field_spec.name,
                        message=f"Row {row_idx}: Failed to convert value '{value}'",
                        value=value,
                    )
                )

        return instance or None

    def _convert_value(self: Self, value: Any, field_spec: FieldSpec) -> Any:
        """Convert value to appropriate type based on field spec."""
        return TypeConverter.convert(value, field_spec.type.value)

    def validate_instance(
        self: Self,
        data: dict[str, Any],
        entity_name: str,
    ) -> list[ValidationIssue]:
        """Validate an extracted instance against the entity spec and profile rules.

        Checks required fields and field-level constraints, then runs the
        profile's ``validation_rules`` through the shared validation engine.
        A record is flat - its children are extracted separately and its
        siblings are not visible - so the rules that need more than one record
        are not run against it; see
        :func:`~metaseed.validators.engine.create_engine_for_extracted_record`.

        Args:
            data: The instance data to validate.
            entity_name: Name of the entity.

        Returns:
            List of validation issues. Empty if the instance passes.
        """
        entity_spec = self.get_entity_spec(entity_name)

        # Check required fields. A field present with a null value is as absent
        # as a missing key, so treat both as a missing required field. Not
        # filled in yet is not wrong: it must not block saving what is there.
        errors = [
            ValidationIssue(
                field=field.name,
                message=f"Required field '{field.name}' is missing",
                kind="completeness",
            )
            for field in entity_spec.fields
            if field.required and data.get(field.name) is None
        ]
        errors.extend(self._constraint_issues(data, entity_spec, entity_name))
        errors.extend(self._profile_rule_issues(data, entity_name))

        return errors

    def _profile_rule_issues(
        self: Self, data: dict[str, Any], entity_name: str
    ) -> list[ValidationIssue]:
        """Run the profile rules a single extracted record can answer.

        Args:
            data: The instance data to validate.
            entity_name: Name of the entity.

        Returns:
            One issue per rule the record violates, each naming the rule.
        """
        engine = self._rule_engines.get(entity_name)
        if engine is None:
            engine = create_engine_for_extracted_record(entity_name, self.profile)
            self._rule_engines[entity_name] = engine
        return [
            ValidationIssue(
                field=error.field,
                message=error.message,
                value=data.get(error.field),
                rule=error.rule,
                kind=error.kind.value,
            )
            for error in engine.validate(data)
        ]

    def _constraint_issues(
        self: Self, data: dict[str, Any], entity_spec: EntitySpec, entity_name: str
    ) -> list[ValidationIssue]:
        """The field constraints the record breaks, as every validation path finds them.

        Type, enum, pattern, length, range and list size, through the entity's
        Pydantic model (``validators.api._pydantic_constraint_errors``): a copy
        of its own once read a list field's enum against the whole list (#712).
        A field holding ``None`` is left to the required-field check above.
        """
        from metaseed.models.factory import create_model_from_spec
        from metaseed.validators.api import _pydantic_constraint_errors

        model = self._constraint_models.get(entity_name)
        if model is None:
            model = create_model_from_spec(entity_spec)
            self._constraint_models[entity_name] = model
        present = {key: value for key, value in data.items() if value is not None}
        issues = []
        for error in _pydantic_constraint_errors(
            present, entity_spec, entity_name, model
        ):
            # A list item's error names its index (``tags.1``); the record's
            # issue is about the field.
            name = error.field.split(".", 1)[0]
            issues.append(
                ValidationIssue(
                    field=name,
                    message=error.message,
                    value=data.get(name),
                    rule=error.rule,
                )
            )
        return issues

    def export_yaml(self: Self, entity_name: str | None = None) -> str:
        """Export extracted entities to YAML.

        Args:
            entity_name: Optional entity name to export. Exports all if None.

        Returns:
            YAML string.
        """
        if entity_name:
            data = {entity_name: self.extracted.get(entity_name, [])}
        else:
            data = self.extracted

        result: str = yaml.dump(
            data, default_flow_style=False, sort_keys=False, allow_unicode=True
        )
        return result

    def export_json(self: Self, entity_name: str | None = None) -> str:
        """Export extracted entities to JSON.

        Args:
            entity_name: Optional entity name to export. Exports all if None.

        Returns:
            JSON string.
        """
        if entity_name:
            data = {entity_name: self.extracted.get(entity_name, [])}
        else:
            data = self.extracted

        return json.dumps(data, indent=2, ensure_ascii=False)


# Convenience functions for stateless usage


def _resolve_mapping(
    mapping: ColumnMapping, headers: list[str], entity_spec: EntitySpec
) -> list[tuple[FieldMapping, FieldSpec]]:
    """Pair each field mapping with its field, refusing names that do not exist.

    Read as an empty cell, a column the table does not have dropped its field
    from every record while the extraction reported no error (#807); a field
    the entity does not have was skipped the same way.

    Args:
        mapping: The column mapping to apply.
        headers: The table's column headers.
        entity_spec: The entity the records are extracted for.

    Returns:
        Each field mapping with the field spec it fills, in mapping order.

    Raises:
        ValueError: Naming every unknown column, with the table's headers, and
            every unknown field, with the entity.
    """
    fields = {field.name: field for field in entity_spec.fields}
    unknown_fields = [
        m.field_name for m in mapping.fields if m.field_name not in fields
    ]
    unknown_columns = [
        m.source_column
        for m in mapping.fields
        if m.source_column and m.source_column not in headers
    ]
    problems = []
    if unknown_columns:
        problems.append(
            f"the table has no column {', '.join(map(repr, unknown_columns))} "
            f"(its columns: {', '.join(headers)})"
        )
    if unknown_fields:
        problems.append(
            f"no field {', '.join(map(repr, unknown_fields))} in {entity_spec.name}"
        )
    if problems:
        raise ValueError(
            f"The mapping names what does not exist: {'; '.join(problems)}."
        )
    return [(m, fields[m.field_name]) for m in mapping.fields]


def parse_file(path: Path, registry: ParserRegistry | None = None) -> ParsedContent:
    """Parse a file into structured content.

    Args:
        path: Path to the file.
        registry: Optional parser registry.

    Returns:
        Parsed content.
    """
    if registry is None:
        registry = create_default_registry()
    return registry.parse(path)
