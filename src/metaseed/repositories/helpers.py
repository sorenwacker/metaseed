"""Shared helper functions for repositories.

These utilities are used by the entity and dataset repositories for common
operations like normalizing references, deriving labels and writing files.
"""

from __future__ import annotations

import copy
import datetime
import json
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import AnyUrl

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from metaseed.api import EntitySchema


def write_json_atomic(path: Path, data: Any) -> None:
    """Write data as JSON to path so a failed write leaves the old file intact.

    The JSON is written beside the target and renamed over it. An interrupted
    or failing write therefore never leaves a truncated file, which is the
    file that would make the next load fail.

    Args:
        path: Target file.
        data: JSON-serializable data; other values are written via ``str``.
    """
    tmp_path = path.with_name(path.name + ".tmp")
    try:
        with tmp_path.open("w") as f:
            json.dump(data, f, indent=2, default=str)
        tmp_path.replace(path)
    finally:
        tmp_path.unlink(missing_ok=True)


class HasIdentifierField(Protocol):
    """A per-type description that names the type's identifier field."""

    @property
    def identifier_field(self) -> str | None:
        """The field holding a record's identifier, if the type has one."""
        ...


def get_identifier(
    data: dict[str, Any], schema: HasIdentifierField | None = None
) -> str | None:
    """Get identifier value from entity data.

    Uses the type's identifier field (the first non-reference field in the
    spec) when its schema is given.

    Args:
        data: Entity data dictionary.
        schema: The entity type's schema, or anything naming its identifier
            field.

    Returns:
        Identifier string if found, None otherwise.
    """
    if schema and schema.identifier_field:
        value = data.get(schema.identifier_field)
        if value:
            return str(value)
    return None


def _label_text(value: Any) -> str | None:
    """The text of a value that can stand on its own as a display label.

    Validation turns ``uri``, ``date`` and ``datetime`` values into URL and
    date objects; they label as their text, so an entity labels the same
    before and after it is validated. Nested entities (dicts, Pydantic models)
    and collections stringify into unreadable dumps and give no label.
    """
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    if isinstance(value, datetime.date):  # also covers datetime.datetime
        return value.isoformat()
    if isinstance(value, AnyUrl):
        return str(value)
    return None


def derive_label(entity_type: str, data: dict[str, Any], spec: Any = None) -> str:
    """Derive a display label from entity data.

    A field explicitly marked ``is_label`` in the spec wins; otherwise the
    convention is the first field. Declaring ``is_label`` lets entities whose
    first field is a parent reference (e.g. isa Source's ``study_id``) show a
    meaningful label instead of the reference.

    Args:
        entity_type: Type of entity.
        data: Entity data dictionary.
        spec: EntityDefSpec with field definitions.

    Returns:
        Derived label string.
    """
    if spec and hasattr(spec, "fields") and spec.fields:
        declared = next(
            (f.name for f in spec.fields if getattr(f, "is_label", None)), None
        )
        label_field = declared or spec.fields[0].name
        value = data.get(label_field)
        # A declared list (e.g. one name per language) labels by its first
        # entry; an undeclared first field that is a list is not a label.
        if declared and isinstance(value, list) and value:
            value = value[0]
        if value:
            text = _label_text(value)
            if text is not None:
                return text[:50]
            # The chosen field holds a nested entity (e.g. isa
            # ProtocolParameter's entity-typed ``parameter_name``); stringifying
            # it yields a dict dump, not a label. Fall through to the first
            # single value instead, skipping references — they identify the
            # parent, not this entity.
            for f in spec.fields:
                if getattr(f, "reference", None) or f.name == label_field:
                    continue
                candidate = data.get(f.name)
                text = _label_text(candidate) if candidate else None
                if text is not None:
                    return text[:50]

    return f"New {entity_type}"


def normalize_reference_fields(
    data: dict[str, Any],
    schema: EntitySchema,
    schema_of: Callable[[str], EntitySchema],
) -> dict[str, Any]:
    """Normalize reference fields in entity data to store IDs instead of embedded objects.

    When an MCP agent creates entities, it may pass embedded objects for reference
    fields (e.g., derives_from: [{name: "SOURCE-001", ...}]). This function
    normalizes such fields to store just the identifiers (e.g., ["SOURCE-001"]).

    Args:
        data: Entity data dictionary (will NOT be modified in-place).
        schema: The entity type's schema.
        schema_of: The schema of a target type, by name
            (``MetaseedClient.get_entity_schema``).

    Returns:
        New dictionary with normalized reference fields.
    """
    # Make a shallow copy to avoid modifying input
    result = copy.copy(data)

    # Get fields that reference other entities
    nested_fields = schema.nested_fields

    for field_name, target_type in nested_fields.items():
        if field_name not in result:
            continue

        value = result[field_name]
        if value is None:
            continue

        # The target type's identifier field names an embedded object
        target_schema = schema_of(target_type)

        # Handle list fields
        if isinstance(value, list):
            normalized_list = []
            for item in value:
                if isinstance(item, dict):
                    # Extract identifier from embedded object
                    item_id = get_identifier(item, target_schema)
                    if item_id:
                        normalized_list.append(item_id)
                elif isinstance(item, str):
                    # Already an ID
                    normalized_list.append(item)
            if normalized_list:
                result[field_name] = normalized_list

        # Handle single entity fields
        elif isinstance(value, dict):
            # Extract identifier from embedded object
            item_id = get_identifier(value, target_schema)
            if item_id:
                result[field_name] = item_id

    return result
