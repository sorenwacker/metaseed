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

from metaseed.cell_text import holds_plain_list, split_list
from metaseed.web.tables import parent_reference_values, table_columns, table_rows
from metaseed.wording import count_of

from ..helpers import (
    error_response,
    get_items_store,
    infer_entity_type_from_field,
    nested_row,
    table_context,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from metaseed.api import MetaseedClient
    from metaseed.api.schema import FieldInfo
    from metaseed.session.state import AppState


def _writable_fields(
    client: MetaseedClient, parent_entity_type: str, field_name: str
) -> dict[str, FieldInfo] | None:
    """The fields a cell, a bulk edit or a paste may write in a row of ``field_name``.

    The row type's fields without the columns naming the parent: those are
    filled from the parent and are the row's link to it, so writing one would
    move the row to another parent. The three routes mutate the same rows and
    share this one answer.

    Args:
        client: The client holding the open dataset.
        parent_entity_type: The type holding the list field.
        field_name: The list field.

    Returns:
        Each writable field's name and schema entry, or ``None`` when the
        field's row type is not known, which leaves the rows' keys unchecked
        as before.
    """
    entity_type = infer_entity_type_from_field(client, parent_entity_type, field_name)
    if entity_type is None:
        return None
    child_schema = client.find_entity_schema(entity_type)
    if child_schema is None:
        return None
    parent_columns = set(
        table_columns(client, entity_type, parent_entity_type)["parent_id_fields"]
    )
    return {f.name: f for f in child_schema.fields if f.name not in parent_columns}


def _cell(writable: dict[str, FieldInfo] | None, field: str, value: Any) -> Any:
    """``value`` typed into ``field``'s cell, as the row holds it.

    A list of plain values is typed as its values separated by commas, as in a
    workbook cell, and held as the list (:mod:`metaseed.cell_text`); held as
    the text, the row was refused on Save as not a list. A blank cell stays
    blank, an absent value.
    """
    info = writable.get(field) if writable else None
    if (
        info is not None
        and isinstance(value, str)
        and value.strip()
        and holds_plain_list(info.type, info.items)
    ):
        return split_list(value)
    return value


def _inline(request: Request) -> bool:
    """Whether the request comes from a record form's inline table.

    Its rows target ``#inline-table-body-<field>``; the nested table's,
    ``#table-body``. The two render their rows with different partials.
    """
    return "inline" in request.headers.get("hx-target", "")


def _row_context(
    columns: dict[str, Any],
    field_name: str,
    parent_entity_type: str,
    entity_type: str,
) -> dict[str, Any]:
    """What a table row partial renders with, besides the row itself."""
    return {
        **columns,
        "field_name": field_name,
        "parent_entity_type": parent_entity_type,
        "entity_type": entity_type,
        "nested_entity_type": entity_type,
    }


def _refuse_a_second_entity(
    client: MetaseedClient, parent_entity_type: str, field_name: str, items: list[Any]
) -> None:
    """Refuse a row for a field that already holds its one entity (ADR 006).

    The table hides "+ Add" once such a field has a row; a request that arrives
    anyway must not add a second.

    Raises:
        HTTPException: 409 when ``field_name`` holds exactly one entity and
            already has a row.
    """
    if (
        items
        and client.find_entity_schema(parent_entity_type) is not None
        and client.holds_exactly_one(parent_entity_type, field_name)
    ):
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
        schema = state.get_or_create_client().find_entity_schema(entity_type)
        if schema is None:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {entity_type}"
            )

        if state.editing_node_id:
            root_node = state.nodes_by_id.get(state.editing_node_id)
            if root_node and root_node.entity_type == entity_type:
                state.nested_edit_stack = []

        nested_fields = schema.nested_fields
        if field_name not in nested_fields:
            raise HTTPException(
                status_code=404, detail=f"Field not found: {field_name}"
            )

        nested_entity_type = nested_fields[field_name]
        _, items = get_items_store(state, entity_type, field_name)

        return templates.TemplateResponse(
            request,
            "partials/table.html",
            table_context(state, entity_type, field_name, nested_entity_type, items),
        )

    @app.post(
        "/table/{parent_entity_type}/{field_name}/row", response_class=HTMLResponse
    )
    async def add_table_row(
        request: Request, parent_entity_type: str, field_name: str
    ) -> HTMLResponse:
        """Add a new row to the nested table."""
        state = get_state()
        client = state.get_or_create_client()

        _, items = get_items_store(state, parent_entity_type, field_name)

        entity_type = infer_entity_type_from_field(
            client, parent_entity_type, field_name
        )
        if entity_type is None:
            raise HTTPException(
                status_code=404,
                detail=f"'{field_name}' is not a nested field of {parent_entity_type}",
            )
        _refuse_a_second_entity(client, parent_entity_type, field_name, items)
        columns = table_columns(client, entity_type, parent_entity_type)

        # The parent's values, for the new row's columns naming it: the open
        # record, or the nested form's row it sits in (#744).
        parent_data: dict[str, Any] = {}
        node = state.nodes_by_id.get(state.editing_node_id or "")
        if columns["parent_id_fields"] and node is not None:
            if node.entity_type == parent_entity_type:
                parent_data = dict(node.data)
            elif state.nested_edit_stack:
                stack = state.nested_edit_stack
                for depth in range(len(stack) - 1, -1, -1):
                    if stack[depth].entity_type == parent_entity_type:
                        parent_data = nested_row(state, depth) or {}
                        break

        new_row: dict[str, Any] = dict.fromkeys(columns["columns"], "")
        new_row.update(
            parent_reference_values(
                client, parent_entity_type, parent_data, entity_type
            )
        )
        new_row["_idx"] = len(items)
        items.append(new_row)

        template_name = (
            "partials/inline_table_row.html"
            if _inline(request)
            else "partials/table_row.html"
        )
        return templates.TemplateResponse(
            request,
            template_name,
            {
                **_row_context(columns, field_name, parent_entity_type, entity_type),
                "row": new_row,
            },
        )

    @app.delete(
        "/table/{parent_entity_type}/{field_name}/row/{idx}",
        response_class=HTMLResponse,
    )
    async def delete_table_row(
        request: Request, parent_entity_type: str, field_name: str, idx: int
    ) -> HTMLResponse:
        """Delete a row from the nested table and answer with the rows left.

        The rows after it are renumbered, so the page gets them all again: a
        row that kept its old number sent its next delete or cell edit to its
        neighbour (docs/architecture/ui-helpers.md).
        """
        state = get_state()
        client = state.get_or_create_client()
        _, items = get_items_store(state, parent_entity_type, field_name)

        if 0 <= idx < len(items):
            del items[idx]
            for i, item in enumerate(items):
                if isinstance(item, dict):
                    item["_idx"] = i

        entity_type = (
            infer_entity_type_from_field(client, parent_entity_type, field_name) or ""
        )
        columns = table_columns(client, entity_type, parent_entity_type)
        template_name = (
            "partials/inline_table_rows.html"
            if _inline(request)
            else "partials/table_rows.html"
        )
        return templates.TemplateResponse(
            request,
            template_name,
            {
                **_row_context(columns, field_name, parent_entity_type, entity_type),
                "rows": table_rows(items),
            },
        )

    @app.post(
        "/table/{parent_entity_type}/{field_name}/row/{idx}/cell",
        response_class=HTMLResponse,
    )
    async def update_table_cell(
        request: Request, parent_entity_type: str, field_name: str, idx: int
    ) -> HTMLResponse:
        """Update a cell value in the nested table."""
        state = get_state()
        client = state.get_or_create_client()
        _, items = get_items_store(state, parent_entity_type, field_name)
        writable = _writable_fields(client, parent_entity_type, field_name)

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
                        and (writable is None or key in writable)
                    ):
                        item[key] = _cell(writable, key, value)

        return HTMLResponse(content="")

    @app.post(
        "/table/{parent_entity_type}/{field_name}/bulk", response_class=HTMLResponse
    )
    async def bulk_update_rows(
        request: Request, parent_entity_type: str, field_name: str
    ) -> HTMLResponse:
        """Bulk update multiple rows with the same value."""
        state = get_state()
        client = state.get_or_create_client()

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

        parent_schema = client.find_entity_schema(parent_entity_type)
        if parent_schema is None:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {parent_entity_type}"
            )

        nested_entity_type = parent_schema.nested_fields.get(field_name)
        if nested_entity_type is None:
            raise HTTPException(
                status_code=404,
                detail=f"'{field_name}' is not a nested field of {parent_entity_type}",
            )

        # The cell editor's gate: all three routes mutate the same items
        # store, so a bulk edit must not write a field the cell editor
        # refuses, the columns naming the parent among them.
        writable = _writable_fields(client, parent_entity_type, field_name)
        if field.startswith("_") or (writable is not None and field not in writable):
            return error_response(
                request,
                templates,
                f"'{field}' is not a field of {nested_entity_type} a table can write",
            )

        _, items = get_items_store(state, parent_entity_type, field_name)

        updated_count = 0
        for idx in indices:
            if 0 <= idx < len(items):
                item = items[idx]
                if isinstance(item, dict):
                    item[field] = _cell(writable, field, value)
                    updated_count += 1

        return templates.TemplateResponse(
            request,
            "partials/table.html",
            {
                **table_context(
                    state,
                    parent_entity_type,
                    field_name,
                    nested_entity_type,
                    items,
                ),
                "notification": {
                    "type": "success",
                    "message": f"Updated {count_of(updated_count, 'row')}",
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
        client = state.get_or_create_client()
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

        # The cell editor's gate: a pasted bogus field name, the internal
        # '_idx' marker or a column naming the parent must not change the
        # rows, and a malformed entry is skipped, not a 500.
        writable = _writable_fields(client, parent_entity_type, field_name)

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
            if writable is not None and field not in writable:
                continue

            if 0 <= idx < len(items):
                item = items[idx]
                if isinstance(item, dict):
                    item[field] = _cell(writable, field, value)
                    updated_count += 1

        return templates.TemplateResponse(
            request,
            "components/notification.html",
            {
                "type": "success",
                "message": f"Pasted {count_of(updated_count, 'cell')}",
            },
        )
