"""Entity templates: every field of an entity, with placeholders to replace.

One table of placeholders serves ``metaseed template``, the MCP tools
``get_entity_template`` and ``get_example_dataset`` (#752). Each placeholder is
valid for its type, a real ISO date rather than ``YYYY-MM-DD``, so a template
or example imports before its values are replaced.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from metaseed.specs.schema import FieldSpec, FieldType

_BY_TYPE: dict[FieldType, Any] = {
    FieldType.INTEGER: 0,
    FieldType.FLOAT: 0.0,
    FieldType.BOOLEAN: False,
    FieldType.DATE: "2024-01-01",
    FieldType.DATETIME: "2024-01-01T00:00:00",
    FieldType.URI: "https://example.com",
    FieldType.LIST: [],
    FieldType.ENTITY: None,
}


def placeholder_value(field: FieldSpec) -> Any:
    """A placeholder valid for ``field``'s type; ``<name>`` for text.

    Args:
        field: The field to fill.

    Returns:
        The placeholder. A list is a new list on every call.
    """
    value = _BY_TYPE.get(field.type, f"<{field.name}>")
    return [] if isinstance(value, list) else value


def entity_template(fields: Iterable[FieldSpec]) -> dict[str, Any]:
    """Every field, in order: a placeholder when required, else ``None``.

    Args:
        fields: The entity's fields.

    Returns:
        The template, keyed by field name.
    """
    return {f.name: placeholder_value(f) if f.required else None for f in fields}
