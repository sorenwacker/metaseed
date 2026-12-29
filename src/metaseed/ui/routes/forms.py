"""Form routes for entity creation and editing.

Provides routes for rendering new entity forms and edit forms.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import Form, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from metaseed.forms import mark_auto_fields
from metaseed.profiles import ProfileFactory
from metaseed.web.tables import field_notes

from ..helpers import (
    build_ancestor_breadcrumb,
    editor_inline_tables,
    form_field_groups,
    get_field_data,
    get_nested_items_for_edit,
)
from .core import (
    dataset_name_step_context,
    get_profile_display_info,
    profile_select_context,
)
from .crud import undeclared_values

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from metaseed.session.state import AppState

UI_DIR = Path(__file__).parent.parent


def register_form_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
    base_url: str = "",
) -> None:
    """Register entity form routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
        base_url: The prefix the app is mounted under.
    """

    def _data_of(node: Any) -> dict[str, Any]:
        """A node's stored values; none for no node."""
        return dict(node.data) if node is not None else {}

    def render_new_form(request: Request, entity_type: str) -> HTMLResponse:
        """The empty form for a new ``entity_type`` of the open session's profile."""
        state = get_state()
        client = state.get_or_create_client()

        schema = client.find_entity_schema(entity_type)
        if schema is None:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {entity_type}"
            )

        state.editing_node_id = None
        state.current_nested_items = {}

        fields = get_field_data(schema)

        auto_values: dict[str, Any] = {}
        auto_fields = mark_auto_fields(client, schema, auto_values)

        from metaseed.examples import example_exists as _example_exists

        example_available = _example_exists(state.profile, client.version)

        return templates.TemplateResponse(
            request,
            "partials/form.html",
            {
                "field_notes": field_notes(client, schema.name),
                "entity_type": entity_type,
                "is_edit": False,
                "node_id": None,
                "description": schema.description,
                "ontology_term": schema.ontology_term,
                **form_field_groups(fields),
                "values": auto_values,
                "auto_fields": auto_fields,
                "current_profile": state.profile,
                "current_version": client.version,
                "example_available": example_available,
            },
        )

    @app.get("/form/{entity_type}", response_class=HTMLResponse)
    async def new_entity_form(request: Request, entity_type: str) -> HTMLResponse:
        """Render a new entity form for the open session; changes nothing else.

        Without a ``profile`` a root entity's form is the standard picker. The
        session itself is set up by ``POST /new-dataset``: a GET goes through
        from any website, so it must not reset what is open (#656).
        """
        asked = request.query_params.get("profile")
        open_profile = get_state().profile
        if asked and asked != open_profile:
            # This route used to switch the session; answering with the open
            # profile's form instead would show one standard's form under
            # another's name.
            raise HTTPException(
                status_code=409,
                detail=f"The open dataset uses {open_profile!r}, not {asked!r}; "
                "start a new dataset to use another standard.",
            )
        if not asked:
            profiles_info = get_profile_display_info(ProfileFactory())
            root_entities = {p["root_entity"] for p in profiles_info}
            if entity_type in root_entities:
                # The same picker /new-dataset shows, with its links under the
                # mount and its import controls.
                return templates.TemplateResponse(
                    request,
                    "partials/profile_select.html",
                    profile_select_context(request, base_url),
                )
        return render_new_form(request, entity_type)

    @app.post("/new-dataset", response_class=HTMLResponse)
    async def create_dataset(
        request: Request,
        profile: str = Form(...),
        version: str = Form(...),
        dataset: str = Form(...),
    ) -> HTMLResponse:
        """Open a new, empty dataset of the chosen standard under ``dataset``.

        A name in use, or one the repository would refuse, returns the name
        step with the reason: pointing the session at a saved dataset's name
        made the first record saved replace that dataset (#656).
        """
        from metaseed.repositories.dataset_repository import dataset_name_from
        from metaseed.session.datasets import validate_dataset_name
        from metaseed.ui.dataset_access import resolve_dataset_manager

        context = dataset_name_step_context(profile, version, base_url)
        if context is None:
            raise HTTPException(
                status_code=404, detail=f"No profile {profile} version {version}"
            )
        # Text that is not a name is made into one, the rule imports follow:
        # "Wheat drought 2024" -> "wheat-drought-2024". A name is kept as typed.
        dataset = dataset.strip()
        if validate_dataset_name(dataset) is not None:
            dataset = dataset_name_from(dataset, fallback="")
        problem = validate_dataset_name(dataset)
        if problem is None and resolve_dataset_manager(
            request.app, get_state()
        ).dataset_exists(dataset):
            problem = (
                f"A dataset named {dataset!r} already exists. "
                "Choose another name, or open it from Datasets."
            )
        if problem is not None:
            return templates.TemplateResponse(
                request,
                "partials/dataset_name.html",
                {**context, "name": dataset, "error": problem},
            )

        get_state().open_dataset(profile, version, name=dataset)
        return render_new_form(request, context["profile"]["root_entity"])

    @app.get("/form/child/{parent_id}/{child_entity_type}", response_class=HTMLResponse)
    async def new_child_entity_form(
        request: Request,
        parent_id: str,
        child_entity_type: str,
        parent_field: str | None = None,
    ) -> HTMLResponse:
        """Render a form for creating a child entity linked to a parent."""
        state = get_state()
        client = state.get_or_create_client()

        parent_node = state.nodes_by_id.get(parent_id)
        if not parent_node:
            raise HTTPException(
                status_code=404, detail=f"Parent node not found: {parent_id}"
            )

        schema = client.find_entity_schema(child_entity_type)
        if schema is None:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {child_entity_type}"
            )

        state.editing_node_id = None
        state.current_nested_items = {}

        fields = get_field_data(schema, exclude_nesting_of=parent_node.entity_type)

        auto_values: dict[str, Any] = {}
        auto_fields = mark_auto_fields(
            client,
            schema,
            auto_values,
            parent_node.entity_type,
            _data_of(parent_node),
        )

        return templates.TemplateResponse(
            request,
            "partials/form.html",
            {
                "field_notes": field_notes(client, schema.name),
                "entity_type": child_entity_type,
                "is_edit": False,
                "node_id": None,
                "parent_id": parent_id,
                "parent_field": parent_field,
                "parent_label": f"{parent_node.entity_type}: {parent_node.label}",
                "description": schema.description,
                "ontology_term": schema.ontology_term,
                **form_field_groups(fields),
                "values": auto_values,
                "auto_fields": auto_fields,
            },
        )

    @app.get("/form/{entity_type}/{node_id}", response_class=HTMLResponse)
    async def edit_entity_form(
        request: Request, entity_type: str, node_id: str
    ) -> HTMLResponse:
        """Render an edit form for an existing entity."""
        state = get_state()
        client = state.get_or_create_client()

        node = state.nodes_by_id.get(node_id)
        if not node:
            raise HTTPException(status_code=404, detail=f"Node not found: {node_id}")

        schema = client.find_entity_schema(entity_type)
        if schema is None:
            raise HTTPException(
                status_code=404, detail=f"Entity type not found: {entity_type}"
            )

        switching_entity = state.editing_node_id != node_id

        state.editing_node_id = node_id
        state.nested_edit_stack = []

        if switching_entity or not state.current_nested_items:
            state.current_nested_items = get_nested_items_for_edit(node, client)

        fields = get_field_data(schema)
        values: dict[str, Any] = {
            **node.data,
            **{
                name: items
                for name, items in state.current_nested_items.items()
                if items
            },
        }

        parent = state.nodes_by_id.get(node.parent_id) if node.parent_id else None
        auto_fields = mark_auto_fields(
            client,
            schema,
            values,
            parent.entity_type if parent else None,
            _data_of(parent),
        )

        inline_tables = editor_inline_tables(state, entity_type)

        child_entity_fields = list(schema.child_fields.items())

        return templates.TemplateResponse(
            request,
            "partials/form.html",
            {
                "field_notes": field_notes(client, schema.name),
                "entity_type": entity_type,
                "is_edit": True,
                "node_id": node_id,
                "node_label": node.label,
                # The chain the node itself records, since nested_edit_stack is
                # cleared above and cannot say where this entity sits.
                "breadcrumb": build_ancestor_breadcrumb(state, node),
                "description": schema.description,
                "ontology_term": schema.ontology_term,
                **form_field_groups(fields),
                "values": values,
                "auto_fields": auto_fields,
                "inline_tables": inline_tables,
                "child_entity_fields": child_entity_fields,
                "undeclared": undeclared_values(client, node_id),
            },
        )
