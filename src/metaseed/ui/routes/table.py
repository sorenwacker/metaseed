"""Table routes for nested entity list management.

Provides routes for viewing and editing nested entity tables.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from metaseed.engine.linking import holds_exactly_one

from ..helpers import (
    build_breadcrumb,
    error_response,
    format_table_rows,
    get_items_store,
    get_parent_id_fields,
    get_reference_fields,
    get_table_column_info,
    infer_entity_type_from_field,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from ..state import AppState


def _refuse_a_second_entity(
    facade: Any, parent_entity_type: str, field_name: str, items: list[Any]
) -> None:
    """Refuse a row for a field that already holds its one entity (ADR 006).

    The table hides "+ Add" once such a field has a row; a request that arrives
    anyway must not add a second.

    Raises:
        HTTPException: 409 when ``field_name`` holds exactly one entity and
            already has a row.
    """
    parent_helper = facade.get_helper(parent_entity_type)
    if parent_helper and items and holds_exactly_one(parent_helper, field_name):
        raise HTTPException(
            status_code=409,
            detail=f"{parent_entity_type}.{field_name} holds exactly one entity",
        )


def register_table_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register table routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
    """

    @app.get("/table/{entity_type}/{field_name}", response_class=HTMLResponse)
    async def table_view(
        request: Request, entity_type: str, field_name: str
    ) -> HTMLResponse:
        """Render the nested table view for a list field."""
        state = get_state()
        facade = state.get_or_create_facade()

        try:
            helper = getattr(facade, entity_type)
        except AttributeError as e:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {entity_type}"
            ) from e

        if state.editing_node_id:
            root_node = state.nodes_by_id.get(state.editing_node_id)
            if root_node and root_node.entity_type == entity_type:
                state.nested_edit_stack = []

        nested_fields = helper.nested_fields
        if field_name not in nested_fields:
            raise HTTPException(
                status_code=404, detail=f"Field not found: {field_name}"
            )

        nested_entity_type = nested_fields[field_name]
        col_info = get_table_column_info(facade, nested_entity_type)
        _, items = get_items_store(state, entity_type, field_name)

        reference_fields = get_reference_fields(
            profile=state.profile,
            version=facade.version,
            entity_type=nested_entity_type,
        )

        parent_id_fields = get_parent_id_fields(reference_fields, entity_type)
        display_columns = [c for c in col_info["columns"] if c not in parent_id_fields]

        rows = format_table_rows(items)

        return templates.TemplateResponse(
            request,
            "partials/table.html",
            {
                "field_name": field_name,
                "entity_type": nested_entity_type,
                "columns": display_columns,
                "column_types": col_info["column_types"],
                "column_constraints": col_info["column_constraints"],
                "column_ontologies": col_info["column_ontologies"],
                "column_options": col_info["column_options"],
                "required_columns": col_info["required_columns"],
                "has_nested_children": col_info["has_nested_children"],
                "reference_fields": reference_fields,
                "rows": rows,
                "parent_entity_type": entity_type,
                "editing_node_id": state.editing_node_id,
                "breadcrumb": build_breadcrumb(state),
                "nested_context": state.nested_edit_stack[-1]
                if state.nested_edit_stack
                else None,
            },
        )

    @app.post(
        "/table/{parent_entity_type}/{field_name}/row", response_class=HTMLResponse
    )
    async def add_table_row(
        request: Request, parent_entity_type: str, field_name: str
    ) -> HTMLResponse:
        """Add a new row to the nested table."""
        state = get_state()
        facade = state.get_or_create_facade()

        _, items = get_items_store(state, parent_entity_type, field_name)

        entity_type = infer_entity_type_from_field(
            facade, parent_entity_type, field_name
        )
        if entity_type is None:
            raise HTTPException(
                status_code=404,
                detail=f"'{field_name}' is not a nested field of {parent_entity_type}",
            )
        _refuse_a_second_entity(facade, parent_entity_type, field_name, items)
        col_info = get_table_column_info(facade, entity_type)

        reference_fields = (
            get_reference_fields(
                profile=state.profile,
                version=facade.version,
                entity_type=entity_type,
            )
            if entity_type
            else {}
        )

        parent_id_fields = get_parent_id_fields(reference_fields, parent_entity_type)

        parent_identifier = ""
        if parent_id_fields and state.editing_node_id:
            node = state.nodes_by_id.get(state.editing_node_id)
            if node:
                parent_data = None
                if node.entity_type == parent_entity_type:
                    if hasattr(node.instance, "model_dump"):
                        parent_data = node.instance.model_dump(exclude_none=True)
                elif state.nested_edit_stack:
                    for ctx in reversed(state.nested_edit_stack):
                        if ctx.entity_type == parent_entity_type:
                            parent_items = state.current_nested_items.get(
                                ctx.field_name, []
                            )
                            if ctx.row_idx < len(parent_items):
                                parent_data = parent_items[ctx.row_idx]
                            break

                if parent_data:
                    for target_field in parent_id_fields.values():
                        if target_field in parent_data:
                            parent_identifier = str(parent_data[target_field])
                            break

        new_row: dict[str, Any] = dict.fromkeys(col_info["columns"], "")
        new_row["_idx"] = len(items)

        for field_name_ref in parent_id_fields:
            if field_name_ref in new_row:
                new_row[field_name_ref] = parent_identifier

        items.append(new_row)

        hx_target = request.headers.get("hx-target", "")
        is_inline = "inline" in hx_target

        template_name = (
            "partials/inline_table_row.html" if is_inline else "partials/table_row.html"
        )

        display_columns = [c for c in col_info["columns"] if c not in parent_id_fields]

        return templates.TemplateResponse(
            request,
            template_name,
            {
                "row": new_row,
                "columns": display_columns,
                "column_types": col_info["column_types"],
                "column_constraints": col_info["column_constraints"],
                "column_ontologies": col_info["column_ontologies"],
                "column_options": col_info["column_options"],
                "reference_fields": reference_fields,
                "parent_id_fields": parent_id_fields,
                "field_name": field_name,
                "parent_entity_type": parent_entity_type,
                "entity_type": entity_type,
                "nested_entity_type": entity_type,
                "has_nested_children": col_info["has_nested_children"],
            },
        )

    @app.delete(
        "/table/{parent_entity_type}/{field_name}/row/{idx}",
        response_class=HTMLResponse,
    )
    async def delete_table_row(
        parent_entity_type: str, field_name: str, idx: int
    ) -> HTMLResponse:
        """Delete a row from the nested table."""
        state = get_state()
        _, items = get_items_store(state, parent_entity_type, field_name)

        if 0 <= idx < len(items):
            del items[idx]
            for i, item in enumerate(items):
                if isinstance(item, dict):
                    item["_idx"] = i

        return HTMLResponse(content="")

    @app.post(
        "/table/{parent_entity_type}/{field_name}/row/{idx}/cell",
        response_class=HTMLResponse,
    )
    async def update_table_cell(
        request: Request, parent_entity_type: str, field_name: str, idx: int
    ) -> HTMLResponse:
        """Update a cell value in the nested table."""
        state = get_state()
        facade = state.get_or_create_facade()
        _, items = get_items_store(state, parent_entity_type, field_name)

        # Get valid fields for the child entity type
        entity_type = infer_entity_type_from_field(
            facade, parent_entity_type, field_name
        )
        valid_fields: set[str] = set()
        if entity_type:
            child_helper = facade.get_helper(entity_type)
            if child_helper:
                valid_fields = set(child_helper.all_fields)

        if 0 <= idx < len(items):
            form_data = await request.form()
            item = items[idx]
            if isinstance(item, dict):
                for key, value in form_data.items():
                    # Only accept valid child entity fields; a non-string
                    # form value is a file part, not a cell value.
                    if (
                        isinstance(value, str)
                        and not key.startswith("_")
                        and (not valid_fields or key in valid_fields)
                    ):
                        item[key] = value

        return HTMLResponse(content="")

    @app.post(
        "/table/{parent_entity_type}/{field_name}/bulk", response_class=HTMLResponse
    )
    async def bulk_update_rows(
        request: Request, parent_entity_type: str, field_name: str
    ) -> HTMLResponse:
        """Bulk update multiple rows with the same value."""
        state = get_state()
        facade = state.get_or_create_facade()

        form_data = await request.form()
        field_raw = form_data.get("bulk-edit-field", "")
        field = field_raw if isinstance(field_raw, str) else ""
        value_raw = form_data.get("bulk-edit-value", "")
        value = value_raw if isinstance(value_raw, str) else ""
        indices_raw = form_data.get("indices", "")
        indices_str = indices_raw if isinstance(indices_raw, str) else ""

        if not field or not indices_str:
            return error_response(request, templates, "Field and indices are required")

        try:
            indices = [int(i.strip()) for i in indices_str.split(",") if i.strip()]
        except ValueError:
            return error_response(request, templates, "Invalid indices format")

        try:
            helper = getattr(facade, parent_entity_type)
        except AttributeError as e:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {parent_entity_type}"
            ) from e

        nested_entity_type = helper.nested_fields.get(field_name)
        if nested_entity_type is None:
            raise HTTPException(
                status_code=404,
                detail=f"'{field_name}' is not a nested field of {parent_entity_type}",
            )

        # Same valid-field gate as the cell editor: all three routes mutate
        # the same items store, so a bulk edit must not write a field name
        # the cell editor would refuse.
        child_helper = facade.get_helper(nested_entity_type)
        valid_fields = set(child_helper.all_fields) if child_helper else set()
        if field.startswith("_") or (valid_fields and field not in valid_fields):
            return error_response(
                request,
                templates,
                f"'{field}' is not a field of {nested_entity_type}",
            )

        _, items = get_items_store(state, parent_entity_type, field_name)

        updated_count = 0
        for idx in indices:
            if 0 <= idx < len(items):
                item = items[idx]
                if isinstance(item, dict):
                    item[field] = value
                    updated_count += 1

        col_info = get_table_column_info(facade, nested_entity_type)

        reference_fields = get_reference_fields(
            profile=state.profile,
            version=facade.version,
            entity_type=nested_entity_type,
        )
        parent_id_fields = get_parent_id_fields(reference_fields, parent_entity_type)
        display_columns = [c for c in col_info["columns"] if c not in parent_id_fields]

        rows = format_table_rows(items)

        return templates.TemplateResponse(
            request,
            "partials/table.html",
            {
                "field_name": field_name,
                "entity_type": nested_entity_type,
                "columns": display_columns,
                "column_types": col_info["column_types"],
                "column_constraints": col_info["column_constraints"],
                "column_ontologies": col_info["column_ontologies"],
                "column_options": col_info["column_options"],
                "required_columns": col_info["required_columns"],
                "has_nested_children": col_info["has_nested_children"],
                "rows": rows,
                "parent_entity_type": parent_entity_type,
                "editing_node_id": state.editing_node_id,
                "breadcrumb": build_breadcrumb(state),
                "nested_context": state.nested_edit_stack[-1]
                if state.nested_edit_stack
                else None,
                "notification": {
                    "type": "success",
                    "message": f"Updated {updated_count} rows",
                },
            },
        )

    @app.post(
        "/table/{parent_entity_type}/{field_name}/paste", response_class=HTMLResponse
    )
    async def paste_cells(
        request: Request, parent_entity_type: str, field_name: str
    ) -> HTMLResponse:
        """Apply pasted cell values from clipboard."""
        state = get_state()
        facade = state.get_or_create_facade()
        form_data = await request.form()
        changes_raw = form_data.get("changes", "[]")
        changes_json = changes_raw if isinstance(changes_raw, str) else "[]"

        try:
            changes = json.loads(changes_json)
        except json.JSONDecodeError:
            return error_response(request, templates, "Invalid paste data format")

        if not isinstance(changes, list):
            return error_response(request, templates, "Invalid paste data format")

        _, items = get_items_store(state, parent_entity_type, field_name)

        # Same valid-field gate as the cell editor: a pasted bogus field name
        # (or the internal '_idx' marker) must not pollute the rows, and a
        # malformed entry is skipped, not a 500.
        entity_type = infer_entity_type_from_field(
            facade, parent_entity_type, field_name
        )
        valid_fields: set[str] = set()
        if entity_type:
            child_helper = facade.get_helper(entity_type)
            if child_helper:
                valid_fields = set(child_helper.all_fields)

        updated_count = 0
        for change in changes:
            if not isinstance(change, dict):
                continue
            idx = change.get("idx")
            field = change.get("field")
            value = change.get("value")

            if not isinstance(idx, int) or isinstance(idx, bool):
                continue
            if not isinstance(field, str) or field.startswith("_"):
                continue
            if valid_fields and field not in valid_fields:
                continue

            if 0 <= idx < len(items):
                item = items[idx]
                if isinstance(item, dict):
                    item[field] = value
                    updated_count += 1

        return templates.TemplateResponse(
            request,
            "components/notification.html",
            {
                "type": "success",
                "message": f"Pasted {updated_count} cells",
            },
        )
