"""Nested entity routes for editing nested items.

Provides routes for editing nested entities within forms.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from metaseed.forms import mark_auto_fields
from metaseed.session.state import NestedEditContext
from metaseed.ui.dataset_access import resolve_dataset_manager
from metaseed.web.tables import field_notes

from ..helpers import (
    build_breadcrumb,
    editor_inline_tables,
    form_field_groups,
    form_rows,
    get_field_data,
    get_items_store,
    nested_row,
    store_children_and_save,
    table_context,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from metaseed.facade import ProfileFacade
    from metaseed.session.state import AppState


def _save_through_the_open_record(
    state: AppState, facade: ProfileFacade, request: Request
) -> str | None:
    """Store the open record's rows and the rows of the open nested forms, then write.

    A row being edited at depth k lives in the rows of the form at depth k-1,
    so each level's rows are copied down into the row they belong to, down to
    the row the first nested form edits. That row is one of the open record's
    rows (``current_nested_items``) and is stored as a record; its form's rows
    are then stored under that record (`store_rows_under`), not folded into the
    row's data, where a new row's blank cells made the model refuse it (#844).

    Returns:
        Why a row was not stored or the dataset was not written, or None when
        every row is stored and the dataset written.
    """
    if not state.editing_node_id or state.editing_node_id not in state.nodes_by_id:
        return "no record is open"
    stack = state.nested_edit_stack
    for depth in range(len(stack) - 1, 0, -1):
        row = nested_row(state, depth)
        if row is not None:
            for nested_field, nested_values in stack[depth].nested_items.items():
                if nested_values:
                    row[nested_field] = nested_values
    open_row = nested_row(state, 0) if stack else None
    stored, save_error = store_children_and_save(
        resolve_dataset_manager(request.app, state),
        facade,
        state.editing_node_id,
        form_rows=None if open_row is None else (open_row, stack[0].nested_items),
    )
    # A refused row is kept in its table, not stored: the save is not "Saved"
    # however the write went (#844).
    if stored.has_errors():
        return "; ".join(stored.errors)
    return save_error


def _coerce_form_value(value: str, field_type: str | None) -> object | None:
    """Coerce a raw form field value to its typed value.

    Args:
        value: Raw string value from the submitted form.
        field_type: The nested field's declared type, if known.

    Returns:
        The typed value, or None when the field was left blank and should be
        dropped. Numeric zero is preserved, unlike a plain truthiness check.
    """
    if value == "":
        return None
    if field_type == "integer":
        with contextlib.suppress(ValueError):
            return int(value)
    elif field_type == "float":
        with contextlib.suppress(ValueError):
            return float(value)
    return value


def _row_data(item: Any) -> dict[str, Any]:
    """A row's values as a dict of its own, whatever the row is stored as."""
    if hasattr(item, "model_dump"):
        data: dict[str, Any] = item.model_dump(exclude_none=True)
        return data
    if isinstance(item, dict):
        return item.copy()
    return {}


def _open_form(
    row: dict[str, Any],
    nested_helper: Any,
    *,
    parent_type: str,
    field_name: str,
    idx: int,
    nested_type: str,
) -> NestedEditContext:
    """The edit context of a row's form, holding the rows nested in that row."""
    context = NestedEditContext(
        field_name=field_name,
        row_idx=idx,
        entity_type=nested_type,
        parent_entity_type=parent_type,
    )
    if nested_helper:
        for nested_field in nested_helper.nested_fields:
            rows = row.get(nested_field)
            if rows and isinstance(rows, list):
                context.nested_items[nested_field] = [
                    i.model_dump() if hasattr(i, "model_dump") else i for i in rows
                ]
    return context


def _apply_form(item: dict[str, Any], form_data: Any, nested_helper: Any) -> None:
    """Write a submitted row form's values into ``item``.

    The form's own rows are not copied here: saving stores them
    (`_save_through_the_open_record`).
    """
    for key, value in form_data.items():
        if key.startswith("_") or not isinstance(value, str):
            continue
        field_type = None
        if nested_helper and key in nested_helper.all_fields:
            field_type = nested_helper.field_info(key).get("type")
        coerced = _coerce_form_value(value, field_type)
        if coerced is not None:
            item[key] = coerced
        elif value == "":
            # A blank submission clears the field, matching the table-cell
            # editors (which write the raw value); otherwise a nested field
            # could never be emptied once set.
            item[key] = ""


def _row_form(
    state: AppState,
    facade: ProfileFacade,
    row: dict[str, Any],
    *,
    parent_type: str,
    field_name: str,
    idx: int,
    nested_type: str | None,
    nested_helper: Any,
) -> dict[str, Any]:
    """The context of ``partials/nested_form.html`` for one row.

    The one builder for opening a row's form and answering its save, which
    each built it in full.
    """
    fields = get_field_data(nested_helper) if nested_helper else []
    values = dict(row)
    # A row directly in the open record takes the record's values for its
    # links; one deeper keeps those it holds, which the save sets (#879).
    holder = (
        state.nodes_by_id.get(state.editing_node_id)
        if state.editing_node_id and not state.nested_edit_stack
        else None
    )
    auto_fields = (
        mark_auto_fields(
            facade,
            nested_helper,
            values,
            parent_type,
            holder.instance.model_dump(exclude_none=True)
            if holder is not None and holder.instance is not None
            else None,
        )
        if nested_helper
        else set()
    )
    inline_tables = {}
    if state.nested_edit_stack:
        ctx = state.nested_edit_stack[-1]
        values.update(ctx.nested_items)
        inline_tables = editor_inline_tables(
            state, facade, nested_type or "", items_source=ctx.nested_items
        )
    return {
        "field_notes": field_notes(facade, nested_helper.name) if nested_helper else {},
        "entity_type": nested_type,
        "parent_entity_type": parent_type,
        "field_name": field_name,
        "row_idx": idx,
        "description": nested_helper.description if nested_helper else "",
        "ontology_term": nested_helper.ontology_term if nested_helper else "",
        **form_field_groups(fields),
        "values": values,
        "auto_fields": auto_fields,
        "editing_node_id": state.editing_node_id,
        "breadcrumb": build_breadcrumb(state),
        "inline_tables": inline_tables,
    }


def register_nested_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register nested entity routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
    """

    @app.get("/nested/{parent_type}/{field_name}/{idx}", response_class=HTMLResponse)
    async def edit_nested_item(
        request: Request, parent_type: str, field_name: str, idx: int
    ) -> HTMLResponse:
        """Edit a nested item (e.g., a Study within an Investigation)."""
        state = get_state()
        facade = state.get_or_create_facade()
        is_resume = request.query_params.get("resume") == "true"

        try:
            parent_helper = getattr(facade, parent_type)
        except AttributeError as e:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {parent_type}"
            ) from e

        if field_name not in parent_helper.nested_fields:
            raise HTTPException(
                status_code=404, detail=f"Field not found: {field_name}"
            )

        nested_entity_type = parent_helper.nested_fields[field_name]
        nested_helper = facade.get_helper(nested_entity_type)
        _, items = get_items_store(state, parent_type, field_name)

        if idx < 0 or idx >= len(items):
            raise HTTPException(status_code=404, detail=f"Row not found: {idx}")

        row = _row_data(items[idx])
        # Resuming returns to the form already on the stack; anything else
        # opens this row's form on top of it.
        if not (is_resume and state.nested_edit_stack):
            state.nested_edit_stack.append(
                _open_form(
                    row,
                    nested_helper,
                    parent_type=parent_type,
                    field_name=field_name,
                    idx=idx,
                    nested_type=nested_entity_type,
                )
            )
        return templates.TemplateResponse(
            request,
            "partials/nested_form.html",
            _row_form(
                state,
                facade,
                row,
                parent_type=parent_type,
                field_name=field_name,
                idx=idx,
                nested_type=nested_entity_type,
                nested_helper=nested_helper,
            ),
        )

    @app.post("/nested/{parent_type}/{field_name}/{idx}", response_class=HTMLResponse)
    async def save_nested_item(
        request: Request, parent_type: str, field_name: str, idx: int
    ) -> HTMLResponse:
        """Save changes to a nested item."""
        state = get_state()
        facade = state.get_or_create_facade()

        # The save is for the form at the top of the stack; its row is in the
        # rows that form sits in, at whatever depth (#828).
        stack = state.nested_edit_stack
        top = stack[-1] if stack else None
        if top is None or (top.parent_entity_type, top.field_name, top.row_idx) != (
            parent_type,
            field_name,
            idx,
        ):
            raise HTTPException(
                status_code=404,
                detail=f"No open form edits {parent_type}.{field_name}[{idx}]",
            )
        items = form_rows(state, len(stack) - 1).get(field_name, [])
        if idx >= len(items):
            raise HTTPException(status_code=404, detail=f"Row not found: {idx}")

        form_data = await request.form()
        go_back = form_data.get("_action") == "back"

        parent_helper = facade.get_helper(parent_type)
        nested_entity_type = (
            parent_helper.nested_fields.get(field_name) if parent_helper else None
        )
        nested_helper = (
            facade.get_helper(nested_entity_type) if nested_entity_type else None
        )

        item = items[idx]
        if isinstance(item, dict):
            _apply_form(item, form_data, nested_helper)

        # Saving the row's form writes the dataset, as the open record's Save
        # does; answering "Saved" for a change held only in the session lost
        # the record when the session ended (#356).
        save_error = _save_through_the_open_record(state, facade, request)

        if go_back:
            if state.nested_edit_stack:
                state.nested_edit_stack.pop()

            return templates.TemplateResponse(
                request,
                "partials/table.html",
                table_context(
                    state,
                    facade,
                    parent_type,
                    field_name,
                    nested_entity_type or "",
                    items,
                ),
            )

        context = _row_form(
            state,
            facade,
            item if isinstance(item, dict) else {},
            parent_type=parent_type,
            field_name=field_name,
            idx=idx,
            nested_type=nested_entity_type,
            nested_helper=nested_helper,
        )
        context["success_message"] = None if save_error else "Saved"
        context["error_message"] = f"Not saved: {save_error}" if save_error else None
        return templates.TemplateResponse(request, "partials/nested_form.html", context)
