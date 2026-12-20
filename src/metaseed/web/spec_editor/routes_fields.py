"""The editor's field routes: add, open, change, delete and move a field."""

from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from metaseed.specs.field_form import FieldForm
from metaseed.specs.schema import EntityDefSpec, FieldSpec

from .editor import Editor, require_entity, spec_in_progress


def register_field_routes(router: APIRouter, editor: Editor) -> None:
    """Register the field routes on ``router``."""

    def _require_field(entity: EntityDefSpec, idx: int) -> FieldSpec:
        """The field at ``idx``, or 404."""
        if idx < 0 or idx >= len(entity.fields):
            raise HTTPException(status_code=404, detail="Field not found")
        return entity.fields[idx]

    @router.post("/entity/{entity_name}/field", response_class=HTMLResponse)
    async def add_field(
        request: Request,
        entity_name: str,
        name: str = Form(...),
        field_type: str = Form("string"),
        items: str = Form(""),
    ) -> HTMLResponse:
        """Add a field; a nested one also gets its parent identifier and back-reference."""
        builder = await editor.open(request)
        require_entity(builder, entity_name)
        name = name.strip()
        try:
            with editor.editing(builder) as spec:
                spec.add_field(
                    entity_name, name, field_type, items=items.strip() or None
                )
        except ValueError as error:
            return editor.entity_editor(request, builder, entity_name, error=str(error))

        entity = spec_in_progress(builder).entities[entity_name]
        builder.editing_field_idx = next(
            i for i, f in enumerate(entity.fields) if f.name == name
        )
        await editor.commit(request, builder)
        return editor.entity_editor(request, builder, entity_name)

    @router.get("/entity/{entity_name}/field/{idx}", response_class=HTMLResponse)
    async def get_field_form(
        request: Request, entity_name: str, idx: int
    ) -> HTMLResponse:
        """Get the field editor."""
        builder = await editor.open(request)
        entity = require_entity(builder, entity_name)
        _require_field(entity, idx)
        builder.editing_field_idx = idx
        return editor.render(
            request,
            "spec_builder/partials/field_form.html",
            {
                "spec": builder.spec,
                "entity_name": entity_name,
                "field": entity.fields[idx],
                "field_idx": idx,
            },
        )

    @router.put("/entity/{entity_name}/field/{idx}", response_class=HTMLResponse)
    async def update_field(
        request: Request,
        entity_name: str,
        idx: int,
        name: str = Form(...),
        field_type: str = Form("string"),
        required: bool = Form(False),
        description: str = Form(""),
        ontology_term: str = Form(""),
        ontologies: str = Form(""),
        within: str = Form(""),
        codename: str = Form(""),
        items: str = Form(""),
        parent_ref: str = Form(""),
        pattern: str = Form(""),
        min_length: str = Form(""),
        max_length: str = Form(""),
        minimum: str = Form(""),
        maximum: str = Form(""),
        min_items: str = Form(""),
        max_items: str = Form(""),
        enum_values: str = Form(""),
        unique_within: str = Form(""),
        reference_scope: str = Form(""),
        reference: str = Form(""),
        owns: bool = Form(False),
        is_identifier: bool = Form(False),
        is_label: bool = Form(False),
        tier: str = Form(""),
        isa_tag: str = Form(""),
        label: str = Form(""),
        unit: str = Form(""),
        example: str = Form(""),
        options: str = Form(""),
        dcat: str = Form(""),
    ) -> HTMLResponse:
        """Change a field."""
        builder = await editor.open(request)
        entity = require_entity(builder, entity_name)
        field = _require_field(entity, idx)

        # Through SpecBuilder.update_field, which checks a rename, rebuilds the
        # field and re-validates the entity, and changes nothing when it
        # refuses. Assigning the form onto a copy skipped all of that: a
        # rename onto a sibling, a second identifier or an unknown isa_tag was
        # reported as saved (#717).
        #
        # The form *replaces* every attribute it carries, constraints included:
        # the editor posts every input on each save, so an empty box means the
        # user cleared it, not that it is unchanged (FieldForm.attributes).
        form = FieldForm(
            name=name,
            field_type=field_type,
            required=required,
            description=description,
            ontology_term=ontology_term,
            ontologies=ontologies,
            within=within,
            codename=codename,
            items=items,
            parent_ref=parent_ref,
            pattern=pattern,
            min_length=min_length,
            max_length=max_length,
            minimum=minimum,
            maximum=maximum,
            min_items=min_items,
            max_items=max_items,
            enum_values=enum_values,
            unique_within=unique_within,
            reference_scope=reference_scope,
            reference=reference,
            owns=owns,
            is_identifier=is_identifier,
            is_label=is_label,
            tier=tier,
            isa_tag=isa_tag,
            label=label,
            unit=unit,
            example=example,
            options=options,
            dcat=dcat,
        )

        try:
            attributes = form.attributes()
            with editor.editing(builder) as spec:
                spec.update_field(entity_name, field.name, **attributes)
        except ValueError as exc:
            return editor.entity_editor(
                request, builder, entity_name, error=f"Field not saved: {exc}"
            )

        builder.editing_field_idx = None
        await editor.commit(request, builder)
        return editor.entity_editor(request, builder, entity_name, success=True)

    @router.delete("/entity/{entity_name}/field/{idx}", response_class=HTMLResponse)
    async def delete_field(
        request: Request, entity_name: str, idx: int
    ) -> HTMLResponse:
        """Delete a field from an entity."""
        builder = await editor.open(request)
        entity = require_entity(builder, entity_name)
        field = _require_field(entity, idx)
        with editor.editing(builder) as spec:
            spec.delete_field(entity_name, field.name)
        builder.editing_field_idx = None
        await editor.commit(request, builder)
        return editor.entity_editor(request, builder, entity_name)

    @router.post(
        "/entity/{entity_name}/field/{idx}/move-up", response_class=HTMLResponse
    )
    async def move_field_up(
        request: Request, entity_name: str, idx: int
    ) -> HTMLResponse:
        """Move a field up in the list."""
        builder = await editor.open(request)
        entity = require_entity(builder, entity_name)
        field = _require_field(entity, idx)
        with editor.editing(builder) as spec:
            spec.move_field(entity_name, field.name, "up")
        await editor.commit(request, builder)
        return editor.entity_editor(request, builder, entity_name)

    @router.post(
        "/entity/{entity_name}/field/{idx}/move-down", response_class=HTMLResponse
    )
    async def move_field_down(
        request: Request, entity_name: str, idx: int
    ) -> HTMLResponse:
        """Move a field down in the list."""
        builder = await editor.open(request)
        entity = require_entity(builder, entity_name)
        field = _require_field(entity, idx)
        with editor.editing(builder) as spec:
            spec.move_field(entity_name, field.name, "down")
        await editor.commit(request, builder)
        return editor.entity_editor(request, builder, entity_name)
