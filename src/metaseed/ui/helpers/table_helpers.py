"""Table helper functions for UI routes.

Contains utility functions for building and formatting inline tables,
table columns, and managing items stores.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from metaseed.facade import ProfileFacade
    from metaseed.session.state import AppState


def infer_entity_type_from_field(
    facade: ProfileFacade,
    parent_entity_type: str,
    field_name: str,
) -> str | None:
    """Resolve the nested entity type for a field from the profile spec.

    Args:
        facade: Profile facade for entity lookups.
        parent_entity_type: Parent entity type (e.g., "Run").
        field_name: Nested field name (e.g., "files", "run_attributes").

    Returns:
        The nested entity type declared for the field, or None if the field is
        not a nested field of the parent. Resolution is spec-driven only - field
        names are never guessed into entity types.
    """
    parent_helper = facade.get_helper(parent_entity_type)
    if not parent_helper:
        return None

    nested_type: str | None = parent_helper.nested_fields.get(field_name)
    return nested_type


def get_table_columns(facade: ProfileFacade, entity_type: str) -> list[str]:
    """Get table columns for a nested entity type."""
    helper = facade.get_helper(entity_type)
    if not helper:
        return ["value"]

    cols = list(helper.required_fields) + list(helper.optional_fields)
    nested = set(helper.nested_fields.keys())
    return [c for c in cols if c not in nested]


def get_table_column_info(facade: ProfileFacade, entity_type: str) -> dict[str, Any]:
    """Get complete column info for a table (types, constraints, required).

    Returns dict with keys: columns, column_types, column_constraints,
    column_ontologies, column_allowed, column_suggestions, required_columns,
    has_nested_children. ``column_allowed`` holds each string column's allowed
    values (``FieldSpec.allowed_values()``), which its cells offer as a
    dropdown; ``column_suggestions`` its suggested values (``options``), which
    its cells list beside a text box (#776).
    """
    helper = facade.get_helper(entity_type)
    if not helper:
        return {
            "columns": ["value"],
            "column_types": {"value": "string"},
            "column_constraints": {},
            "column_ontologies": {},
            "column_allowed": {},
            "column_suggestions": {},
            "required_columns": set(),
            "has_nested_children": False,
        }

    columns = get_table_columns(facade, entity_type)

    column_types = {}
    column_constraints = {}
    column_ontologies = {}
    column_allowed = {}
    column_suggestions = {}
    for col in columns:
        info = helper.field_info(col)
        column_types[col] = info.get("type", "string")
        constraints = info.get("constraints", {})
        if constraints:
            column_constraints[col] = constraints
        ontologies = info.get("ontologies")
        if ontologies:
            column_ontologies[col] = ontologies
        if column_types[col] == "string":
            if info.get("allowed_values"):
                column_allowed[col] = info["allowed_values"]
            elif info.get("options"):
                column_suggestions[col] = info["options"]

    return {
        "columns": columns,
        "column_types": column_types,
        "column_constraints": column_constraints,
        "column_ontologies": column_ontologies,
        "column_allowed": column_allowed,
        "column_suggestions": column_suggestions,
        "required_columns": set(helper.required_fields),
        "has_nested_children": bool(helper.nested_fields),
    }


def build_inline_tables(
    state: AppState,
    facade: ProfileFacade,
    entity_type: str,
    items_source: dict[str, list[Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Build inline table data for all nested fields of an entity type.

    Args:
        state: Application state containing nested items.
        facade: Profile facade for entity metadata.
        entity_type: Parent entity type (e.g., "Study").
        items_source: Optional dict to get items from instead of state.current_nested_items.
                     Used when building tables for nested edit contexts.

    Returns:
        Dictionary mapping field names to table data:
        {
            "contacts": {
                "columns": [...],
                "rows": [...],
                "column_types": {...},
                ...
            },
            ...
        }
    """
    # Import here to avoid circular imports
    from metaseed.engine.linking import holds_exactly_one
    from metaseed.ui.services.heading_note import field_notes

    from .navigation_helpers import get_parent_id_fields, reference_targets

    helper = facade.get_helper(entity_type)
    if not helper:
        return {}

    # Use provided items_source or fall back to state.current_nested_items
    source = items_source if items_source is not None else state.current_nested_items

    inline_tables: dict[str, dict[str, Any]] = {}

    # The record whose form shows these tables, so each row can open the
    # record it stands for. A nested-edit context has no stored record.
    parent = (
        state.nodes_by_id.get(state.editing_node_id or "")
        if items_source is None
        else None
    )

    # Build map of field_name -> nested_type from spec
    field_to_type = dict(helper.nested_fields)

    for field_name, nested_type in field_to_type.items():
        col_info = get_table_column_info(facade, nested_type)

        # Get items from source
        items = source.get(field_name, [])

        # Format rows
        rows = format_table_rows(items)
        if parent is not None:
            held = [
                child.id
                for child in parent.children
                if child.entity_type == nested_type
                and child.parent_field in (None, field_name)
            ]
            # Matched in order, and only when every row has its record: a
            # partial match would open the wrong record.
            if len(held) == len(rows):
                for row, node_id in zip(rows, held, strict=True):
                    row["_node_id"] = node_id

        reference_fields = reference_targets(facade, nested_type)
        parent_id_fields = get_parent_id_fields(reference_fields, entity_type)

        # Filter out parent ID fields from display columns (relationship is implied by nesting)
        display_columns = [c for c in col_info["columns"] if c not in parent_id_fields]

        inline_tables[field_name] = {
            "columns": display_columns,
            "rows": rows,
            "column_types": col_info["column_types"],
            "column_constraints": col_info["column_constraints"],
            "column_ontologies": col_info["column_ontologies"],
            "column_allowed": col_info["column_allowed"],
            "column_suggestions": col_info["column_suggestions"],
            "required_columns": col_info["required_columns"],
            "has_nested_children": col_info["has_nested_children"],
            "reference_fields": reference_fields,
            "parent_id_fields": parent_id_fields,
            "nested_entity_type": nested_type,
            # What a heading shows on hover: the note a form label shows.
            "column_notes": field_notes(
                facade.get_helper(nested_type), facade.profile_spec
            )
            if facade.get_helper(nested_type) is not None
            else {},
            # The table is the only place the field appears (ADR 006), so it
            # carries whether the field is required and holds exactly one.
            "required": field_name in helper.required_fields,
            "single": holds_exactly_one(helper, field_name),
        }

    return inline_tables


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


def format_table_rows(items: list[Any]) -> list[dict[str, Any]]:
    """Format items for table row rendering."""
    rows: list[dict[str, Any]] = []
    for i, item in enumerate(items):
        if hasattr(item, "model_dump"):
            row = item.model_dump(exclude_none=True)
        elif isinstance(item, dict):
            row = item.copy()
        else:
            row = {"value": str(item)}
        row["_idx"] = i
        rows.append(row)
    return rows


def table_context(
    state: AppState,
    facade: ProfileFacade,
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
        state: The session, for the open record, breadcrumb and nested context.
        facade: Profile facade for the column metadata.
        parent_entity_type: The entity type holding the list field.
        field_name: The list field the table shows.
        nested_entity_type: The entity type of the field's rows.
        items: The rows.

    Returns:
        The template context; a route adds only what is its own, such as a
        notification.
    """
    from .navigation_helpers import (
        build_breadcrumb,
        get_parent_id_fields,
        reference_targets,
    )

    col_info = get_table_column_info(facade, nested_entity_type)
    reference_fields = reference_targets(facade, nested_entity_type)
    parent_id_fields = get_parent_id_fields(reference_fields, parent_entity_type)
    return {
        "field_name": field_name,
        "entity_type": nested_entity_type,
        # The parent's identifier is implied by the nesting.
        "columns": [c for c in col_info["columns"] if c not in parent_id_fields],
        "column_types": col_info["column_types"],
        "column_constraints": col_info["column_constraints"],
        "column_ontologies": col_info["column_ontologies"],
        "column_allowed": col_info["column_allowed"],
        "column_suggestions": col_info["column_suggestions"],
        "required_columns": col_info["required_columns"],
        "has_nested_children": col_info["has_nested_children"],
        "reference_fields": reference_fields,
        "rows": format_table_rows(items),
        "parent_entity_type": parent_entity_type,
        "editing_node_id": state.editing_node_id,
        "breadcrumb": build_breadcrumb(state),
        "nested_context": state.nested_edit_stack[-1]
        if state.nested_edit_stack
        else None,
    }


__all__ = [
    "build_inline_tables",
    "form_rows",
    "format_table_rows",
    "get_items_store",
    "get_table_column_info",
    "get_table_columns",
    "table_context",
]
