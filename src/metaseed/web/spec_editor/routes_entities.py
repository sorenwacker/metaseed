"""The editor's entity routes: list, add, open, change and delete an entity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from .editor import Editor, require_entity, spec_in_progress

if TYPE_CHECKING:
    from metaseed.session.spec_builder import SpecBuilderState


def register_entity_routes(router: APIRouter, editor: Editor) -> None:  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    """Register the entity routes on ``router``."""

    def _entity_list(
        request: Request, builder: SpecBuilderState, error: str | None = None
    ) -> HTMLResponse:
        spec = spec_in_progress(builder)
        return editor.render(
            request,
            "spec_builder/partials/entities_list.html",
            {
                "entities": spec.entities,
                "editing_entity": builder.editing_entity,
                "root_entity": spec.root_entity,
                "error": error,
            },
        )

    @router.get("/entities", response_class=HTMLResponse)
    async def get_entities_list(request: Request) -> HTMLResponse:
        """Get the entities list panel."""
        return _entity_list(request, await editor.open(request))

    @router.post("/entity", response_class=HTMLResponse)
    async def add_entity(request: Request, name: str = Form(...)) -> HTMLResponse:
        """Add an entity; the first one becomes the root."""
        builder = await editor.open(request)
        name = name.strip()
        try:
            with editor.editing(builder) as spec:
                spec.add_entity(name)
                if not spec.spec.root_entity:
                    spec.set_root_entity(name)
        except ValueError as error:
            return _entity_list(request, builder, str(error))

        builder.editing_entity = name
        builder.editing_field_idx = None
        await editor.commit(request, builder)
        return editor.entity_editor(request, builder, name)

    @router.get("/entity/{name}", response_class=HTMLResponse)
    async def get_entity(request: Request, name: str) -> HTMLResponse:
        """Get the entity editor."""
        builder = await editor.open(request)
        require_entity(builder, name)
        builder.editing_entity = name
        builder.editing_field_idx = None
        return editor.entity_editor(request, builder, name)

    @router.put("/entity/{name}", response_class=HTMLResponse)
    async def update_entity(
        request: Request,
        name: str,
        new_name: str = Form(None, alias="name"),
        description: str = Form(""),
        ontology_term: str = Form(""),
        seek_role: str | None = Form(None),
        seek_template: str | None = Form(None),
        seek_extended_metadata: str | None = Form(None),
    ) -> HTMLResponse:
        """Change an entity's details, SEEK settings and name, all or none."""
        builder = await editor.open(request)
        require_entity(builder, name)
        final_name = (new_name or "").strip() or name

        # Only a SEEK setting the form carried changes, so a post that omits
        # one (an API caller) keeps the saved one. FastAPI reads an empty
        # option as None, so presence comes from the raw form.
        posted = await request.form()
        seek: dict[str, str | None] = {}
        if "seek_role" in posted:
            # Passed as sent: the builder refuses a role SEEK does not have,
            # where mapping it to None cleared the entity's mapping unasked.
            seek["seek_role"] = (seek_role or "").strip() or None
        if "seek_template" in posted:
            seek["seek_template"] = (seek_template or "").strip() or None
        if "seek_extended_metadata" in posted:
            seek["seek_extended_metadata"] = (
                seek_extended_metadata or ""
            ).strip() or None

        # One copy for every step, so a refused rename leaves the description
        # and the SEEK settings as they were too.
        try:
            with editor.editing(builder) as spec:
                spec.update_entity(
                    name,
                    description=description.strip(),
                    ontology_term=ontology_term.strip(),
                    **seek,
                )
                if final_name != name:
                    spec.rename_entity(name, final_name)
        except ValueError as error:
            return editor.entity_editor(request, builder, name, error=str(error))

        if final_name != name and builder.editing_entity == name:
            builder.editing_entity = final_name
        await editor.commit(request, builder)
        return editor.entity_editor(
            request, builder, final_name, confirmation="Applied"
        )

    @router.delete("/entity/{name}", response_class=HTMLResponse)
    async def delete_entity(request: Request, name: str) -> HTMLResponse:
        """Delete an entity and what names it (``SpecBuilder.delete_entity``)."""
        builder = await editor.open(request)
        require_entity(builder, name)
        rules_before = len(spec_in_progress(builder).validation_rules)
        with editor.editing(builder) as spec:
            spec.delete_entity(name)

        if builder.editing_entity == name:
            builder.editing_entity = None
            builder.editing_field_idx = None
        if len(spec_in_progress(builder).validation_rules) != rules_before:
            # The rules shifted, so an index into the old list names another.
            builder.editing_rule_idx = None
        await editor.commit(request, builder)
        return _entity_list(request, builder)
