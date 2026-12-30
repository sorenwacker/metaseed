"""What is metaseed's own about its tables: where a form's rows are, and the table pages.

The tables' context is built by :mod:`metaseed.web.tables`, which metaseed-hub
uses too; this module passes it the rows metaseed's session holds (ADR 013).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.web.tables import (
    build_inline_tables,
    stored_rows,
    table_columns,
    table_rows,
)

if TYPE_CHECKING:
    from metaseed.api import MetaseedClient
    from metaseed.session.state import AppState


def infer_entity_type_from_field(
    client: MetaseedClient,
    parent_entity_type: str,
    field_name: str,
) -> str | None:
    """Resolve the nested entity type for a field from the profile spec.

    Args:
        client: The client holding the open dataset.
        parent_entity_type: Parent entity type (e.g., "Run").
        field_name: Nested field name (e.g., "files", "run_attributes").

    Returns:
        The nested entity type declared for the field, or None if the field is
        not a nested field of the parent. Resolution is spec-driven only - field
        names are never guessed into entity types.
    """
    parent_schema = client.find_entity_schema(parent_entity_type)
    if parent_schema is None:
        return None
    return parent_schema.nested_fields.get(field_name)


def editor_inline_tables(
    state: AppState,
    entity_type: str,
    items_source: dict[str, list[Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """The inline tables of metaseed's form, with the rows held in the session.

    :func:`metaseed.web.tables.build_inline_tables` with this editor's rows
    (ADR 013): the open record's (``state.current_nested_items``), or a nested
    form's (``items_source``). A row of the open record carries the node id of
    the stored record it stands for, so its **Edit** opens that record.

    Args:
        state: The session, with the open record, its rows and the client.
        entity_type: The type of the record whose form shows the tables.
        items_source: A nested form's rows, in place of the open record's.

    Returns:
        A table per nested field of ``entity_type``.
    """
    client = state.get_or_create_client()
    schema = client.find_entity_schema(entity_type)
    if schema is None:
        return {}
    source = items_source if items_source is not None else state.current_nested_items
    # The record whose form shows these tables. A nested form has no stored
    # record of its own.
    parent = (
        state.nodes_by_id.get(state.editing_node_id or "")
        if items_source is None
        else None
    )
    rows_by_field: dict[str, list[dict[str, Any]]] = {}
    for field_name, nested_type in schema.nested_fields.items():
        rows = table_rows(source.get(field_name, []))
        if parent is not None:
            stored = stored_rows(parent, field_name, nested_type)
            # Matched in order, and only when every row has its record: a
            # partial match would open the wrong record.
            if len(stored) == len(rows):
                for row, record in zip(rows, stored, strict=True):
                    row["_node_id"] = record["_node_id"]
        rows_by_field[field_name] = rows
    return build_inline_tables(client, entity_type, rows_by_field)


def get_items_store(
    state: AppState, parent_entity_type: str, field_name: str
) -> tuple[dict[str, Any], list[Any]]:
    """Get the correct items store and items list based on context.

    Returns (items_store dict, items list for field_name).
    """
    nested_context = state.nested_edit_stack[-1] if state.nested_edit_stack else None
    if nested_context and nested_context.entity_type == parent_entity_type:
        items_store = nested_context.nested_items
    else:
        items_store = state.current_nested_items

    if field_name not in items_store:
        items_store[field_name] = []

    return items_store, items_store[field_name]


def form_rows(state: AppState, depth: int) -> dict[str, list[Any]]:
    """The rows the nested form at ``depth`` of the editing stack sits in.

    The form at depth k edits a row of the form at depth k-1; the form at
    depth 0 edits a row of the open record (``current_nested_items``). Saving
    a form and reading its row both resolve it here, so a form any number of
    levels down finds its row (#744, #828).

    Args:
        state: The session, with its nested editing stack.
        depth: The form's position in ``state.nested_edit_stack``.

    Returns:
        The rows by field name, the form's own field among them.
    """
    stack = state.nested_edit_stack
    return stack[depth - 1].nested_items if depth else state.current_nested_items


def nested_row(state: AppState, depth: int) -> dict[str, Any] | None:
    """The row the nested form at ``depth`` of the editing stack edits.

    The nested forms stack: a Study row of the open record, then one of that
    Study's ObservationUnit rows, and so on. The row a form at depth k edits is
    in the rows of the form at depth k-1; at depth 0, in the open record's
    rows (``current_nested_items``). Reading every level from the open
    record's rows left a row added two levels down without its parent
    reference (#744).

    Args:
        state: The session, with its nested editing stack.
        depth: The form's position in ``state.nested_edit_stack``.

    Returns:
        The row, or ``None`` when its index is out of range or it is not a row.
    """
    context = state.nested_edit_stack[depth]
    rows = form_rows(state, depth).get(context.field_name, [])
    if context.row_idx < len(rows) and isinstance(rows[context.row_idx], dict):
        row: dict[str, Any] = rows[context.row_idx]
        return row
    return None


def table_context(
    state: AppState,
    parent_entity_type: str,
    field_name: str,
    nested_entity_type: str,
    items: list[Any],
) -> dict[str, Any]:
    """The context ``partials/table.html`` renders the nested-list table with.

    The one builder for every route that shows the table (opening it, a bulk
    edit, Save & Back from a nested form), so it looks the same however it was
    reached. Save & Back once built a context of its own without the column
    metadata and the nested-edit context: plain text cells, no required
    markers, and a Back button to the root form (#822).

    Args:
        state: The session, for the open record, breadcrumb, nested context
            and the client the column metadata comes from.
        parent_entity_type: The entity type holding the list field.
        field_name: The list field the table shows.
        nested_entity_type: The entity type of the field's rows.
        items: The rows.

    Returns:
        The template context; a route adds only what is its own, such as a
        notification.
    """
    from .navigation_helpers import build_breadcrumb

    client = state.get_or_create_client()
    columns = table_columns(client, nested_entity_type, parent_entity_type)
    parent_schema = client.find_entity_schema(parent_entity_type)
    field_label = parent_schema.field_label(field_name) if parent_schema else field_name
    return {
        **columns,
        "field_name": field_name,
        "field_label": field_label,
        "entity_type": nested_entity_type,
        "rows": table_rows(items),
        "parent_entity_type": parent_entity_type,
        "editing_node_id": state.editing_node_id,
        "breadcrumb": build_breadcrumb(state),
        "nested_context": state.nested_edit_stack[-1]
        if state.nested_edit_stack
        else None,
    }


__all__ = [
    "editor_inline_tables",
    "form_rows",
    "get_items_store",
    "infer_entity_type_from_field",
    "nested_row",
    "table_context",
]
