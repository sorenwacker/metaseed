"""Entity management routes for the Spec Builder.

Handles CRUD operations for entities within a specification.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.schema import SEEK_ROLES, SeekEntityConfig
from metaseed.ui.spec_builder.access import (
    entity_editor_response,
    require_entity,
    require_spec,
)

if TYPE_CHECKING:
    from .state import SpecBuilderState


def _with_role(
    seek: SeekEntityConfig | None, role: str | None
) -> SeekEntityConfig | None:
    """``seek`` with only its role changed (#523).

    The entity editor shows the role alone, so its template, Extended Metadata
    Type and groups, measurement and technology types stay. The block goes only
    when nothing is left in it.
    """
    updated = (seek or SeekEntityConfig()).model_copy(update={"role": role})
    return updated if updated.model_dump(exclude_none=True) else None


def register_entity_routes(  # noqa: C901
    router: APIRouter,
    templates: Jinja2Templates,
    get_builder_state: Callable[[], SpecBuilderState],
    _base_url: str = "",
) -> None:
    """Register entity management routes.

    Args:
        router: The APIRouter to add routes to.
        templates: Jinja2Templates instance.
        get_builder_state: Callable to get builder state.
        _base_url: Base URL prefix for all links (no trailing slash).
            Currently unused.
    """

    def _require_spec() -> SpecBuilderState:
        return require_spec(get_builder_state)

    _require_entity = require_entity

    def _entity_list_response(
        request: Request, builder: SpecBuilderState, error: str | None = None
    ) -> HTMLResponse:
        """Helper to return entity list template response."""
        assert builder.spec is not None  # guaranteed by _require_spec
        return templates.TemplateResponse(
            request,
            "spec_builder/partials/entities_list.html",
            {
                "entities": builder.spec.entities,
                "editing_entity": builder.editing_entity,
                "root_entity": builder.spec.root_entity,
                "error": error,
            },
        )

    def _entity_editor_response(
        request: Request,
        builder: SpecBuilderState,
        entity_name: str,
        error: str | None = None,
        success: bool = False,
    ) -> HTMLResponse:
        return entity_editor_response(
            templates, request, builder, entity_name, error, success
        )

    @router.get("/entities", response_class=HTMLResponse)
    async def get_entities_list(request: Request) -> HTMLResponse:
        """Get the entities list panel."""
        builder = _require_spec()
        return _entity_list_response(request, builder)

    @router.post("/entity", response_class=HTMLResponse)
    async def add_entity(
        request: Request,
        name: str = Form(...),
    ) -> HTMLResponse:
        """Add a new entity."""
        builder = _require_spec()
        assert builder.spec is not None  # guaranteed by _require_spec
        name = name.strip()
        try:
            SpecBuilder.from_spec(builder.spec).add_entity(name)
        except ValueError as error:
            return _entity_list_response(request, builder, str(error))

        builder.editing_entity = name
        builder.editing_field_idx = None
        builder.mark_changed()

        # If first entity and no root set, make it the root
        if not builder.spec.root_entity:
            builder.spec.root_entity = name

        return _entity_editor_response(request, builder, name)

    @router.get("/entity/{name}", response_class=HTMLResponse)
    async def get_entity(request: Request, name: str) -> HTMLResponse:
        """Get entity editor form."""
        builder = _require_spec()
        _require_entity(builder, name)
        builder.editing_entity = name
        builder.editing_field_idx = None

        return _entity_editor_response(request, builder, name)

    @router.put("/entity/{name}", response_class=HTMLResponse)
    async def update_entity(
        request: Request,
        name: str,
        new_name: str = Form(None, alias="name"),
        description: str = Form(""),
        ontology_term: str = Form(""),
        seek_role: str | None = Form(None),
    ) -> HTMLResponse:
        """Update entity metadata, including rename."""
        builder = _require_spec()
        assert builder.spec is not None  # guaranteed by _require_spec
        _require_entity(builder, name)

        # The rename is the step that can be refused, so it runs first: a
        # refusal then returns before any other edit reaches the draft.
        final_name = name
        if new_name and new_name.strip() != name:
            new_name = new_name.strip()
            try:
                SpecBuilder.from_spec(builder.spec).rename_entity(name, new_name)
            except ValueError as error:
                return _entity_editor_response(request, builder, name, error=str(error))

            # Update editing state (UI concern, not handled by the engine)
            if builder.editing_entity == name:
                builder.editing_entity = new_name

            final_name = new_name

        entity = builder.spec.entities[final_name]
        entity.description = description.strip()
        entity.ontology_term = ontology_term.strip() or None
        # Only touch the role when the form carried the field, so a post that
        # omits it (an API caller) keeps a saved one. FastAPI reads the "none"
        # option's empty value as None, so presence comes from the raw form.
        if "seek_role" in await request.form():
            role = (seek_role or "").strip()
            entity.seek = _with_role(entity.seek, role if role in SEEK_ROLES else None)

        builder.mark_changed()

        return _entity_editor_response(request, builder, final_name, success=True)

    @router.delete("/entity/{name}", response_class=HTMLResponse)
    async def delete_entity(request: Request, name: str) -> HTMLResponse:
        """Delete an entity."""
        builder = _require_spec()
        assert builder.spec is not None  # guaranteed by _require_spec
        _require_entity(builder, name)
        SpecBuilder.from_spec(builder.spec).delete_entity(name)

        # Clear editing state if we were editing this entity (UI concern)
        if builder.editing_entity == name:
            builder.editing_entity = None
            builder.editing_field_idx = None

        builder.mark_changed()

        return _entity_list_response(request, builder)
