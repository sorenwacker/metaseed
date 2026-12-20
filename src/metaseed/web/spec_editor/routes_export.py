"""The editor's views of the whole draft: diagram data, YAML, downloads, notes."""

from __future__ import annotations

from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.linkml import to_linkml_yaml
from metaseed.specs.schema import ProfileSpec
from metaseed.specs.spec_yaml import load_spec_yaml

from ..downloads import documentation_download
from .diagram import diagram_entities
from .editor import Editor, spec_in_progress

_NOTES = "spec_builder/partials/notes_panel.html"


def _safe_filename(name: str) -> str:
    """A spec name reduced to something safe inside a header.

    The name is interpolated into `Content-Disposition: ... filename="{}"`. A
    quote would close the filename and let the rest read as further header
    content; a newline would split the header. Both are the user's own text, so
    they are removed here rather than forbidden when the spec is named.
    """
    cleaned = "".join(ch for ch in name if ch.isalnum() or ch in "-_.")
    return cleaned or "profile"


def spec_mapping(data: object) -> dict[str, Any]:
    """The parsed YAML as a mapping, or 400: a spec's root is always one."""
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=400, detail="Invalid YAML: root must be a mapping"
        )
    return data


def _download(content: str, filename: str) -> StreamingResponse:
    return StreamingResponse(
        iter([content]),
        media_type="application/x-yaml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def register_export_routes(router: APIRouter, editor: Editor) -> None:
    """Register the diagram, YAML, download and notes routes on ``router``."""

    @router.get("/graph-data", response_class=JSONResponse)
    async def get_graph_data(request: Request) -> JSONResponse:
        """The entities the diagram draws, for its refresh after an edit; none without a draft."""
        spec = (await editor.store.open(request, for_edit=False)).spec
        if spec is None:
            return JSONResponse({"entities": {}, "root_entity": None})
        return JSONResponse(
            {"entities": diagram_entities(spec), "root_entity": spec.root_entity}
        )

    @router.get("/preview", response_class=HTMLResponse)
    async def preview_yaml(request: Request) -> HTMLResponse:
        """The draft as YAML, editable."""
        spec = spec_in_progress(await editor.open(request))
        return editor.render(
            request,
            "spec_builder/partials/yaml_preview.html",
            {"yaml_content": SpecBuilder.from_spec(spec).to_yaml()},
        )

    @router.post("/apply-yaml", response_class=HTMLResponse)
    async def apply_yaml_edit(request: Request) -> Response:
        """Replace the draft with the YAML the preview posted; a refused one changes nothing."""
        builder = await editor.open(request)
        try:
            data = spec_mapping(load_spec_yaml((await request.body()).decode("utf-8")))
        except (yaml.YAMLError, UnicodeDecodeError) as exc:
            raise HTTPException(
                status_code=400, detail=f"Invalid YAML syntax: {exc}"
            ) from exc
        try:
            # A pydantic ValidationError is a ValueError.
            spec = ProfileSpec.model_validate(data)
        except ValueError as exc:
            raise HTTPException(
                status_code=400, detail=f"Failed to parse spec: {exc}"
            ) from exc
        builder.spec = spec
        builder.editing_entity = (
            builder.editing_entity if builder.editing_entity in spec.entities else None
        )
        builder.editing_field_idx = None
        builder.editing_rule_idx = None
        await editor.commit(request, builder)
        return Response(status_code=200, content="YAML applied successfully")

    @router.get("/export")
    async def export_yaml(request: Request) -> StreamingResponse:
        """Download the draft as metaseed YAML."""
        spec = spec_in_progress(await editor.open(request))
        return _download(
            SpecBuilder.from_spec(spec).to_yaml(),
            f"{_safe_filename(spec.name or '')}.yaml",
        )

    @router.get("/export/linkml")
    async def export_linkml(request: Request) -> StreamingResponse:
        """Download the draft as a LinkML schema, for LinkML's own tools."""
        spec = spec_in_progress(await editor.open(request))
        return _download(
            to_linkml_yaml(spec), f"{_safe_filename(spec.name or '')}.linkml.yaml"
        )

    @router.get("/export/doc/{format_type}")
    async def export_documentation(request: Request, format_type: str) -> Response:
        """Download the draft's documentation, as Markdown or an ``xlsx`` workbook."""
        spec = spec_in_progress(await editor.open(request))
        return documentation_download(spec, format_type)

    @router.get("/notes", response_class=HTMLResponse)
    async def get_notes(request: Request) -> HTMLResponse:
        """The notes panel."""
        builder = await editor.open(request)
        return editor.render(
            request, _NOTES, {"notes": builder.notes, "spec": builder.spec}
        )

    @router.post("/notes", response_class=HTMLResponse)
    async def save_notes(request: Request) -> HTMLResponse:
        """Store the draft's notes."""
        builder = await editor.open(request)
        notes = (await request.form()).get("notes", "")
        builder.notes = notes if isinstance(notes, str) else ""
        await editor.commit(request, builder)
        return editor.render(
            request,
            _NOTES,
            {"notes": builder.notes, "spec": builder.spec, "saved": True},
        )
