"""The inline tables of a record's form: metaseed builds them, the host passes the rows.

A record's form shows each nested field as a table under Related Entities.
metaseed's editor and metaseed-hub built that table's context each, and the two
had drifted (ADR 013, metaseed-hub #397). The context is built here, once; the
host passes the rows, because where they are differs: metaseed's editor holds
them in the session until Save, the hub's cells save each stored record on blur.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from metaseed.specs.heading_note import heading_note
from metaseed.specs.schema import PRIMITIVE_TYPES, applies_to_entity

if TYPE_CHECKING:
    from metaseed.api import MetaseedClient
    from metaseed.session.state import TreeNode
    from metaseed.specs.schema import ProfileSpec

__all__ = [
    "build_inline_tables",
    "field_notes",
    "get_parent_id_fields",
    "inline_table",
    "parent_reference_values",
    "reference_targets",
    "stored_rows",
    "table_columns",
    "table_rows",
    "values_table",
]

#: The keys every table carries, whatever its kind, so a template reads them
#: without asking which kind it has.
_NO_COLUMN_METADATA: dict[str, Any] = {
    "column_constraints": {},
    "column_ontologies": {},
    "column_allowed": {},
    "column_suggestions": {},
    "column_notes": {},
    "column_labels": {},
    "required_columns": [],
    "reference_fields": {},
    "parent_id_fields": {},
    "has_nested_children": False,
}


def field_notes(
    client: MetaseedClient, entity_type: str, *, spec: ProfileSpec | None = None
) -> dict[str, str]:
    """Field name -> the note its form label and its column heading show.

    Built by :func:`heading_note`, the note on an exported column heading, so
    the editor and the workbook describe a field in the same words. The rules
    come from the profile however it was given, by name or as a spec: a
    profile loaded by name once had no spec to read them from, which left the
    rules out of every note of metaseed's MIAPPE form.

    Args:
        client: The client holding the open dataset.
        entity_type: The entity type whose fields to describe.
        spec: The client's ``profile_spec``, where the caller has read it:
            each read is a copy of the whole profile.

    Returns:
        A note for each field that has something to say; nothing for a type
        the profile does not define.
    """
    schema = client.find_entity_schema(entity_type)
    if schema is None:
        return {}
    profile = spec if spec is not None else client.profile_spec
    rules = [
        rule
        for rule in profile.validation_rules
        if applies_to_entity(rule.applies_to, schema.name)
    ]
    notes = {
        field.name: heading_note(field.name, field, rules)
        for field in profile.entities[schema.name].fields
    }
    return {name: note for name, note in notes.items() if note}


def reference_targets(
    client: MetaseedClient, entity_type: str
) -> dict[str, dict[str, str]]:
    """The reference fields of ``entity_type``, each with what it targets.

    ``EntitySchema.reference_fields``, from the engine's one reference
    resolver (#756), in the shape the tables and ``/api/reference-fields``
    give it.

    Args:
        client: The client holding the open dataset.
        entity_type: The entity type; unknown or empty gives no fields.

    Returns:
        ``{field: {"target_entity": ..., "target_field": ...}}``.
    """
    schema = client.find_entity_schema(entity_type) if entity_type else None
    references = schema.reference_fields if schema else {}
    return {
        field: {"target_entity": target_type, "target_field": target_field}
        for field, (target_type, target_field) in references.items()
    }


def get_parent_id_fields(
    client: MetaseedClient, entity_type: str, parent_entity_type: str
) -> dict[str, str]:
    """The columns a nested ``entity_type`` row names its parent in.

    Its parent links (:meth:`~metaseed.api.MetaseedClient.parent_links`,
    #879): read-only in its table and filled from the parent. Taken by what
    they reference, not by their name, so a child naming its Study in
    ``study_ref`` is read as one naming it in ``study_id``; a list reference,
    such as MIAPPE's ``Event.observation_unit_ids``, is not one.

    Args:
        client: The client holding the open dataset.
        entity_type: The nested type.
        parent_entity_type: The type it is nested in.

    Returns:
        ``{field: target_field}``, e.g. ``{"study_id": "unique_id"}``.
    """
    if not entity_type or client.find_entity_schema(entity_type) is None:
        return {}
    return client.parent_links(entity_type, parent_entity_type)


def table_columns(
    client: MetaseedClient,
    entity_type: str,
    parent_entity_type: str | None = None,
    *,
    spec: ProfileSpec | None = None,
) -> dict[str, Any]:
    """The column metadata of a table of ``entity_type`` rows.

    Args:
        client: The client holding the open dataset.
        entity_type: The type of the rows.
        parent_entity_type: The type the rows are nested in, whose reference
            columns are ``parent_id_fields``; ``None`` names no parent.
        spec: The client's ``profile_spec``, for the notes; see
            :func:`field_notes`.

    Returns:
        ``columns`` (the fields that hold a value, required first),
        ``column_types``, ``column_constraints``, ``column_ontologies``,
        ``column_allowed`` (a string column's ``FieldSpec.allowed_values()``,
        a validation rule's enum among them, #876), ``column_suggestions`` (its
        ``options`` where it has no allowed values, #776), ``column_notes``,
        ``required_columns``, ``reference_fields``, ``parent_id_fields`` and
        ``has_nested_children``. A type the profile does not define gives one
        ``value`` column.
    """
    schema = client.find_entity_schema(entity_type)
    if schema is None:
        return {
            "columns": ["value"],
            "column_types": {"value": "string"},
            **_NO_COLUMN_METADATA,
            "column_labels": {"value": "Value"},
        }

    nested = set(schema.nested_fields)
    columns = [
        name
        for name in [*schema.required_fields, *schema.optional_fields]
        if name not in nested
    ]
    column_types: dict[str, str] = {}
    column_constraints: dict[str, dict[str, Any]] = {}
    column_ontologies: dict[str, list[str]] = {}
    column_allowed: dict[str, list[Any]] = {}
    column_suggestions: dict[str, list[Any]] = {}
    for column in columns:
        info = schema.field(column)
        column_types[column] = info.type
        if info.constraints:
            column_constraints[column] = info.constraints
        if info.ontologies:
            column_ontologies[column] = info.ontologies
        if column_types[column] == "string":
            if info.allowed_values:
                column_allowed[column] = info.allowed_values
            elif info.options:
                column_suggestions[column] = info.options

    references = reference_targets(client, entity_type)
    return {
        "columns": columns,
        "column_types": column_types,
        "column_constraints": column_constraints,
        "column_ontologies": column_ontologies,
        "column_allowed": column_allowed,
        "column_suggestions": column_suggestions,
        "column_notes": field_notes(client, entity_type, spec=spec),
        "column_labels": {
            column: schema.field(column).display_label for column in columns
        },
        "required_columns": list(schema.required_fields),
        "reference_fields": references,
        "parent_id_fields": get_parent_id_fields(
            client, entity_type, parent_entity_type
        )
        if parent_entity_type
        else {},
        "has_nested_children": bool(nested),
    }


def table_rows(items: list[Any]) -> list[dict[str, Any]]:
    """Rows from records or values, each with its position ``_idx``.

    Args:
        items: Records (mappings) or plain values.

    Returns:
        One row per item; a plain value becomes ``{"value": ...}``.
    """
    rows: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        row = dict(item) if isinstance(item, Mapping) else {"value": item}
        row["_idx"] = index
        rows.append(row)
    return rows


def stored_rows(
    parent: TreeNode, field_name: str, entity_type: str
) -> list[dict[str, Any]]:
    """Rows from the stored children of ``parent`` in one field.

    A child is in the field when it is of the field's type and its
    ``parent_field`` names the field or nothing (a record loaded without one).

    Args:
        parent: The record whose form shows the table.
        field_name: The nested field.
        entity_type: The field's item type.

    Returns:
        A row per child, in order, each with ``_idx`` and its node id
        ``_node_id``. The values are whole: a cell saves what it holds, so a
        value shortened for display would be written back.
    """
    children = [
        child
        for child in parent.children
        if child.entity_type == entity_type and child.parent_field in (None, field_name)
    ]
    rows = table_rows([dict(child.data) for child in children])
    for row, child in zip(rows, children, strict=True):
        row["_node_id"] = child.id
    return rows


def values_table(
    field_name: str,
    item_type: str,
    rows: list[dict[str, Any]],
    *,
    required: bool = False,
) -> dict[str, Any]:
    """The table of a list of plain values: one ``value`` column of ``item_type``.

    Args:
        field_name: The list field.
        item_type: The values' type, such as ``string`` or ``integer``.
        rows: The rows, as :func:`table_rows` makes them from the values.
        required: Whether the field is required.

    Returns:
        The table's context, with the keys an entity table has.
    """
    return {
        "kind": "values",
        "field_name": field_name,
        "nested_entity_type": item_type,
        "columns": ["value"],
        "column_types": {"value": item_type.lower()},
        **_NO_COLUMN_METADATA,
        "column_labels": {"value": "Value"},
        "rows": rows,
        "required": required,
        "single": False,
        "error": None,
    }


def inline_table(
    client: MetaseedClient,
    parent_entity_type: str,
    field_name: str,
    rows: list[dict[str, Any]],
    *,
    spec: ProfileSpec | None = None,
) -> dict[str, Any]:
    """One nested field's table, with the rows the host passes.

    Args:
        client: The client holding the open dataset.
        parent_entity_type: The type of the record whose form shows the table.
        field_name: The nested field: a list of entities, one entity, or a
            list of plain values.
        rows: The rows, each with ``_idx``, and ``_node_id`` where it stands
            for a stored record.
        spec: The client's ``profile_spec``, for the notes; see
            :func:`field_notes`.

    Returns:
        The table's context: ``kind`` (``"entities"`` or ``"values"``), the
        :func:`table_columns` metadata, ``rows``, ``nested_entity_type``,
        ``required``, ``single`` (the field holds exactly one entity, ADR 006),
        and ``error`` for an item type the profile does not define.

    Raises:
        KeyError: If ``field_name`` is not a field of ``parent_entity_type``.
    """
    parent_schema = client.get_entity_schema(parent_entity_type)
    item_type = parent_schema.field(field_name).items or ""
    required = field_name in parent_schema.required_fields
    if item_type.lower() in PRIMITIVE_TYPES:
        return values_table(field_name, item_type, rows, required=required)
    table = {
        "kind": "entities",
        "field_name": field_name,
        "nested_entity_type": item_type,
        "rows": rows,
        "required": required,
        "single": client.holds_exactly_one(parent_entity_type, field_name),
        "error": None,
    }
    if client.find_entity_schema(item_type) is None:
        return {
            **table,
            "columns": [],
            "column_types": {},
            **_NO_COLUMN_METADATA,
            "rows": [],
            "error": f"Unknown entity type: {item_type}",
        }
    return {
        **table_columns(client, item_type, parent_entity_type, spec=spec),
        **table,
    }


def build_inline_tables(
    client: MetaseedClient,
    entity_type: str,
    rows_by_field: dict[str, list[dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    """The tables of a record's form, one per field named in ``rows_by_field``.

    Args:
        client: The client holding the open dataset.
        entity_type: The type of the record whose form shows the tables.
        rows_by_field: The rows of each nested field to show, from the host.

    Returns:
        :func:`inline_table` of each field, in the order given. The profile
        is read once for all of them.
    """
    spec = client.profile_spec
    return {
        field_name: inline_table(client, entity_type, field_name, rows, spec=spec)
        for field_name, rows in rows_by_field.items()
    }


def parent_reference_values(
    client: MetaseedClient,
    parent_entity_type: str,
    parent_data: dict[str, Any],
    entity_type: str,
) -> dict[str, str]:
    """The values a new ``entity_type`` row takes for its columns naming the parent.

    Each such column (:func:`get_parent_id_fields`) gets the value of the
    field it targets, read from the parent; a column whose target the parent
    has no value in is left out.

    Args:
        client: The client holding the open dataset.
        parent_entity_type: The type of the parent.
        parent_data: The parent's values.
        entity_type: The type of the new row.

    Returns:
        ``{column: value}``.
    """
    columns = get_parent_id_fields(client, entity_type, parent_entity_type)
    return {
        column: str(parent_data[target])
        for column, target in columns.items()
        if parent_data.get(target) not in (None, "")
    }
