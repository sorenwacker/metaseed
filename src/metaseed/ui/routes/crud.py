"""Entity CRUD routes for create, update, and delete operations.

Provides routes for entity lifecycle management.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from metaseed.api import EntityNotFoundError, ValidationError
from metaseed.forms import mark_auto_fields
from metaseed.ui.dataset_access import resolve_dataset_manager
from metaseed.web.tables import field_notes

from ..helpers import (
    FormContext,
    build_ancestor_breadcrumb,
    collect_form_values,
    editor_inline_tables,
    extract_nested_items,
    field_errors_from_validation,
    format_missing_required,
    format_validation_errors,
    missing_required_fields,
    store_children_and_save,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from fastapi import FastAPI

    from metaseed.api import EntitySchema, MetaseedClient
    from metaseed.session.state import AppState


def _created_message(
    entity_type: str, label: str, warning: str | None
) -> tuple[str, str]:
    """The notification text and type after creating an entity."""
    if warning:
        return (
            f"Saved draft {entity_type}: {label} (incomplete — {warning})",
            "warning",
        )
    return f"Created {entity_type}: {label}", "success"


def _with_save_error(
    message: str, message_type: str, save_error: str | None
) -> tuple[str, str]:
    """Append an auto-save failure to a notification, demoting it to a warning."""
    if save_error is None:
        return message, message_type
    return f"{message} (not saved: {save_error})", "warning"


def register_entity_crud_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
    base_url: str = "",
) -> None:
    """Register entity CRUD routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
        base_url: Base URL prefix for the application (e.g., "/hub").
            Should not have a trailing slash. Defaults to empty string.
    """
    from ..helpers import error_response

    @app.post("/entity", response_class=HTMLResponse)
    async def create_entity(request: Request) -> HTMLResponse:
        """Create a new root record from the new-record form."""
        state = get_state()
        client = state.get_or_create_client()

        form_data = await request.form()
        entity_type_raw = form_data.get("_entity_type")

        if not entity_type_raw or not isinstance(entity_type_raw, str):
            return error_response(request, templates, "Entity type is required")

        schema = client.find_entity_schema(entity_type_raw)
        if schema is None:
            return error_response(
                request, templates, f"Unknown entity type: {entity_type_raw}"
            )
        entity_type = schema.name

        values = collect_form_values(dict(form_data), schema)

        # Progressive editing: creating an entity must never be blocked by
        # validation. When the values are valid, create normally; otherwise save
        # an incomplete draft (skip_validation) and surface the issues as a
        # non-blocking warning, so a user can create a root entity and fill its
        # required children afterwards.
        try:
            record = client.check_data(entity_type, values)
            # Building no longer fails on a missing required field, so the
            # guidance has to be looked for rather than caught.
            missing = missing_required_fields(schema, record)
            warning = format_missing_required(missing) or None
            field_errors: dict[str, str] = dict.fromkeys(
                missing, "This field is required"
            )
        except ValidationError as e:
            record = values
            warning = format_validation_errors(e)
            field_errors = field_errors_from_validation(e)

        # A root record: a child is added as a row of its parent's table and
        # stored when the parent is saved (ui-helpers.md).
        node = state.add_node(entity_type, record, skip_validation=warning is not None)
        state.editing_node_id = node.id
        state.current_nested_items = extract_nested_items(node.data, schema)

        save_error = resolve_dataset_manager(request.app, state).auto_save()

        message, message_type = _with_save_error(
            *_created_message(entity_type, node.label, warning), save_error
        )

        return render_entity_form(
            request,
            templates,
            state,
            entity_type,
            node.id,
            node.data,
            message,
            message_type=message_type,
            created=True,
            field_errors=field_errors,
        )

    @app.put("/entity/{node_id}", response_class=HTMLResponse)
    async def update_entity(request: Request, node_id: str) -> HTMLResponse:
        """Update an existing entity."""
        state = get_state()
        client = state.get_or_create_client()

        node = state.nodes_by_id.get(node_id)
        if not node:
            return error_response(request, templates, f"Node not found: {node_id}")

        form_data = await request.form()
        entity_type = node.entity_type

        schema = client.find_entity_schema(entity_type)
        if schema is None:
            return error_response(
                request, templates, f"Unknown entity type: {entity_type}"
            )

        values = collect_form_values(dict(form_data), schema)

        # Nested entity items are materialized as standalone child nodes by
        # materialize_nested_children below, so they are intentionally not
        # embedded into the parent here -- embedding as well would list each item
        # twice in the edit view (once from the parent, once from the child node).

        # Saving must never be blocked by validation. Persist the parent as a
        # draft (skip_validation) when it is incomplete, collecting the issues as
        # a non-blocking warning alongside any child reference-linking failures.
        try:
            record = client.check_data(entity_type, values)
            # As on create: a missing required field no longer raises, so the
            # warning has to be looked for rather than caught.
            missing = missing_required_fields(schema, record)
            parent_warning = format_missing_required(missing) or None
            field_errors: dict[str, str] = dict.fromkeys(
                missing, "This field is required"
            )
        except ValidationError as e:
            record = values
            parent_warning = format_validation_errors(e)
            field_errors = field_errors_from_validation(e)

        # The answer names the record as saved, a new title included.
        node = (
            state.update_node(
                node_id, record, skip_validation=parent_warning is not None
            )
            or node
        )

        # Always persist — a draft save is not rejected for incompleteness.
        validation_result, save_error = store_children_and_save(
            resolve_dataset_manager(request.app, state), node_id
        )

        action = form_data.get("_action", "")

        if parent_warning:
            msg = f"Saved draft {entity_type}: {node.label} (incomplete — {parent_warning})"
            msg_type = "warning"
        else:
            msg = f"Saved {entity_type}: {node.label}"
            msg_type = "success"
        if validation_result.errors:
            # A refused row stays in its table and is not stored
            # (system-specification.md, Saving rows). Listed with the
            # record's own problems, it read as saved.
            msg = f"{msg}. Not saved: {'; '.join(validation_result.errors)}"
            msg_type = "warning"
        msg, msg_type = _with_save_error(msg, msg_type, save_error)

        if action == "back":
            return templates.TemplateResponse(
                request,
                "index.html",
                {
                    "tree_nodes": state.get_tree_data(),
                    "root_types": state.get_root_entity_types()[:3],
                    "current_profile": state.profile,
                    "version": client.version,
                    "notification": {"type": msg_type, "message": msg},
                    "base_url": base_url,
                },
            )

        stored = state.nodes_by_id.get(node_id)
        return render_entity_form(
            request,
            templates,
            state,
            entity_type,
            node_id,
            stored.data if stored is not None else record,
            msg,
            message_type=msg_type,
            created=False,
            field_errors=field_errors,
        )

    _register_remove_undeclared(app, templates, get_state)

    @app.delete("/entity/{node_id}", response_class=HTMLResponse)
    async def delete_entity(request: Request, node_id: str) -> HTMLResponse:
        """Delete an entity."""
        state = get_state()

        node = state.nodes_by_id.get(node_id)
        if not node:
            return error_response(request, templates, f"Node not found: {node_id}")

        entity_type = node.entity_type
        label = node.label

        state.delete_node(node_id)

        save_error = resolve_dataset_manager(request.app, state).auto_save()

        message, _ = _with_save_error(
            f"Deleted {entity_type}: {label}", "warning", save_error
        )
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "tree_nodes": state.get_tree_data(),
                "root_types": state.get_root_entity_types()[:3],
                "current_profile": state.profile,
                "version": state.get_or_create_client().version,
                "notification": {
                    "type": "warning",
                    "message": message,
                },
                "base_url": base_url,
            },
        )


def _register_remove_undeclared(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register the route that removes a stored value the profile does not define."""
    from ..helpers import error_response

    @app.delete("/entity/{node_id}/undeclared/{field}", response_class=HTMLResponse)
    async def remove_undeclared(
        request: Request, node_id: str, field: str
    ) -> HTMLResponse:
        """Remove a stored value the profile has no field for, and save."""
        state = get_state()
        node = state.nodes_by_id.get(node_id)
        if not node:
            return error_response(request, templates, f"Node not found: {node_id}")

        state.get_or_create_client().remove_undeclared(node_id, field)
        state.invalidate_cache()
        node = state.nodes_by_id[node_id]

        save_error = resolve_dataset_manager(request.app, state).auto_save()
        message, message_type = _with_save_error(
            f"Removed {field} from {node.entity_type}: {node.label}",
            "success",
            save_error,
        )
        return render_entity_form(
            request,
            templates,
            state,
            node.entity_type,
            node_id,
            node.data,
            message,
            message_type=message_type,
        )


def undeclared_values(client: MetaseedClient, node_id: str | None) -> dict[str, Any]:
    """The stored values of an entity under fields its profile does not define."""
    if not node_id:
        return {}
    try:
        return dict(client.get_entity(node_id).undeclared)
    except EntityNotFoundError:
        return {}


def _build_form_context(
    schema: EntitySchema,
    values: dict[str, Any],
    node_id: str | None,
    state: AppState,
) -> FormContext:
    """Build a FormContext with auto-populated fields.

    Args:
        schema: The record's entity schema.
        values: Form values dict.
        node_id: Node ID if editing, None if creating.
        state: The session, for the client, the parent and the inline tables.

    Returns:
        Populated FormContext instance.
    """
    node = state.nodes_by_id.get(node_id) if node_id else None
    parent = state.nodes_by_id.get(node.parent_id) if node and node.parent_id else None
    auto_fields = mark_auto_fields(
        state.get_or_create_client(),
        schema,
        values,
        parent.entity_type if parent else None,
        dict(parent.data) if parent is not None else None,
    )

    return FormContext(
        entity_type=schema.name,
        schema=schema,
        values=values,
        node_id=node_id,
        auto_fields=auto_fields,
        inline_tables=editor_inline_tables(state, schema.name),
    )


def record_form_context(
    state: AppState, schema: EntitySchema, node_id: str, values: Mapping[str, Any]
) -> dict[str, Any]:
    """The form of a stored record: as it opens, and as its Save draws it again.

    The two were built apart, and the form drawn after a Save had no
    breadcrumb: an Assay opened under its Study read *Entities > Assay* once
    saved (docs/specification/system-specification.md, *Saving rows in the web
    interface*).

    Args:
        state: The session, for the client, the record and its parents.
        schema: The record's entity schema.
        node_id: The record.
        values: The values the form shows.

    Returns:
        The template context of ``partials/form.html``; a route adds only what
        is its own, such as a notification.
    """
    client = state.get_or_create_client()
    ctx = _build_form_context(schema, dict(values), node_id, state)
    node = state.nodes_by_id.get(node_id)
    return {
        "field_notes": field_notes(client, schema.name),
        "entity_type": ctx.entity_type,
        "is_edit": ctx.is_edit,
        "node_id": ctx.node_id,
        "node_label": node.label if node is not None else "",
        # The chain the node itself records: where it sits in the dataset.
        "breadcrumb": build_ancestor_breadcrumb(state, node)
        if node is not None
        else [],
        "description": ctx.description,
        "ontology_term": ctx.ontology_term,
        "required_fields": ctx.get_required_fields(),
        "optional_fields": ctx.get_optional_fields(),
        "nested_fields": ctx.get_nested_fields(),
        "values": ctx.values,
        "auto_fields": ctx.auto_fields,
        "inline_tables": ctx.inline_tables,
        "undeclared": undeclared_values(client, node_id),
    }


def render_entity_form(
    request: Request,
    templates: Jinja2Templates,
    state: AppState,
    entity_type: str,
    node_id: str,
    stored: Mapping[str, Any],
    message: str,
    message_type: str = "success",
    created: bool = False,
    field_errors: dict[str, str] | None = None,
) -> HTMLResponse:
    """Render entity form after successful create/update."""
    client = state.get_or_create_client()
    schema = client.get_entity_schema(entity_type)

    from .import_export import adapter_switch, export_options_for_profile

    export_options = export_options_for_profile(state.profile, adapter_switch(request))

    response = templates.TemplateResponse(
        request,
        "partials/form.html",
        {
            **record_form_context(state, schema, node_id, stored),
            "notification": (
                {"type": message_type, "message": message} if message else None
            ),
            "field_errors": field_errors or {},
            "export_options": export_options,
        },
    )
    response.headers["HX-Trigger"] = "entityCreated" if created else "entityUpdated"
    return response
