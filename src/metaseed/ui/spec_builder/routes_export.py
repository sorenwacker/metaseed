"""Export, import, and save routes for the Spec Builder.

Handles preview, export, import, save, and graph data operations.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import yaml
from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from fastapi.templating import Jinja2Templates

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.linkml import profile_from_document
from metaseed.specs.schema import ProfileSpec
from metaseed.specs.spec_yaml import load_spec_yaml

from ..helpers.spec_builder_helpers import spec_to_yaml
from ..routes.explore import documentation_download
from .access import require_spec, spec_in_progress

if TYPE_CHECKING:
    from ..spec_persistence import SpecPersistence
    from .state import SpecBuilderState


def _spec_mapping(data: object) -> dict[str, Any]:
    """The parsed YAML as a mapping, or 400: a spec's root is always one."""
    if not isinstance(data, dict):
        raise HTTPException(
            status_code=400, detail="Invalid YAML: root must be a mapping"
        )
    return data


def _safe_filename(name: str) -> str:
    """A spec name reduced to something safe inside a header.

    The name is interpolated into `Content-Disposition: ... filename="{}"`. A
    quote would close the filename and let the rest read as further header
    content; a newline would split the header. Both are the user's own text, so
    they are removed here rather than forbidden when the spec is named.
    """
    cleaned = "".join(
        ch for ch in name if ch.isalnum() or (ch in "-_." and ch not in "\r\n")
    )
    return cleaned or "profile"


def register_export_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    router: APIRouter,
    templates: Jinja2Templates,
    get_builder_state: Callable[[], SpecBuilderState],
    persistence: SpecPersistence | None = None,
    base_url: str = "",
) -> None:
    """Register export and save routes.

    Args:
        router: The APIRouter to add routes to.
        templates: Jinja2Templates instance.
        get_builder_state: Callable to get builder state.
        persistence: Optional persistence interface. If not provided, uses
            FilesystemSpecPersistence for backward compatibility.
    """
    if persistence is None:
        from metaseed.ui.spec_filesystem import FilesystemSpecPersistence

        persistence = FilesystemSpecPersistence()

    def _require_spec() -> SpecBuilderState:
        return require_spec(get_builder_state)

    @router.get("/graph-data", response_class=JSONResponse)
    async def get_graph_data() -> JSONResponse:
        """Get entity data for graph refresh."""
        builder = get_builder_state()
        if builder.spec is None:
            return JSONResponse({"entities": {}, "root_entity": None})

        entities_data = {
            name: {
                "ontology_term": entity.ontology_term,
                "description": entity.description or "",
                "fields": [
                    {
                        "name": f.name,
                        "type": f.type.value
                        if hasattr(f.type, "value")
                        else str(f.type),
                        "required": f.required,
                        "items": f.items,
                        "reference": f.reference,
                    }
                    for f in entity.fields
                ],
            }
            for name, entity in builder.spec.entities.items()
        }

        return JSONResponse(
            {
                "entities": entities_data,
                "root_entity": builder.spec.root_entity,
            }
        )

    @router.get("/preview", response_class=HTMLResponse)
    async def preview_yaml(request: Request) -> HTMLResponse:
        """Get YAML preview of the current spec."""
        builder = _require_spec()
        spec = spec_in_progress(builder)
        yaml_content = spec_to_yaml(spec)

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/yaml_preview.html",
            {"yaml_content": yaml_content},
        )

    @router.get("/export")
    async def export_yaml(_request: Request) -> StreamingResponse:
        """Download the spec as a YAML file."""
        builder = _require_spec()
        spec = spec_in_progress(builder)
        yaml_content = spec_to_yaml(spec)
        filename = f"{_safe_filename(spec.name or '')}.yaml"

        return StreamingResponse(
            iter([yaml_content]),
            media_type="application/x-yaml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/export/linkml")
    async def export_linkml(_request: Request) -> StreamingResponse:
        """Download the spec as a LinkML schema, for LinkML's own tools."""
        from metaseed.specs.linkml import to_linkml_yaml

        builder = _require_spec()
        spec = spec_in_progress(builder)
        filename = f"{_safe_filename(spec.name or '')}.linkml.yaml"

        return StreamingResponse(
            iter([to_linkml_yaml(spec)]),
            media_type="application/x-yaml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @router.get("/export/doc/{format_type}")
    async def export_documentation(format_type: str) -> Response:
        """Download the draft's documentation, as Markdown or an ``xlsx`` workbook."""
        builder = _require_spec()
        spec = spec_in_progress(builder)
        return documentation_download(spec, format_type)

    @router.post("/save", response_class=HTMLResponse)
    async def save_to_filesystem(request: Request) -> HTMLResponse:
        """Save the spec to the specs directory."""
        builder = _require_spec()
        spec = spec_in_progress(builder)

        # Apply any included metadata from the form
        form_data = await request.form()

        def _form_text(key: str) -> str | None:
            """Return a text form field, ignoring file uploads."""
            value = form_data.get(key)
            return value if isinstance(value, str) else None

        # Through the builder, as the metadata form goes: this route assigned
        # any root unchecked while that one refused it (#717). A value the
        # form leaves empty keeps what the draft holds.
        editor = SpecBuilder(spec)
        if root_entity := (_form_text("root_entity") or "").strip():
            try:
                editor.set_root_entity(root_entity)
            except ValueError as exc:
                return templates.TemplateResponse(
                    request,
                    "spec_builder/partials/save_result.html",
                    {"error": str(exc)},
                )
        editor.set_metadata(
            **{
                key: value.strip()
                for key in (
                    "name",
                    "version",
                    "display_name",
                    "description",
                    "ontology",
                )
                if (value := _form_text(key))
            }
        )

        if not spec.name:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {"error": "Profile name is required before saving"},
            )

        try:
            # Notes travel through the port with the spec: computing a path
            # from the returned location and writing beside it went around the
            # abstraction that decides where specs live at all.
            saved_path = await persistence.save(spec, notes=builder.notes)

            builder.mark_saved()
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {"success": True, "path": str(saved_path)},
            )
        except (ValueError, OSError) as e:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {"error": str(e)},
            )

    @router.delete("/user-spec/{name}/{version}", response_class=HTMLResponse)
    async def delete_user_spec_route(
        _request: Request, name: str, version: str
    ) -> Response:
        """Delete a user-created specification."""
        try:
            deleted = await persistence.delete(name, version)
            if deleted:
                return Response(status_code=200)
            raise HTTPException(
                status_code=404, detail=f"Spec {name} v{version} not found"
            )
        except ValueError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e
        except OSError as e:
            raise HTTPException(status_code=500, detail=str(e)) from e

    @router.post("/apply-yaml", response_class=HTMLResponse)
    async def apply_yaml_edit(request: Request) -> Response:
        """Apply edited YAML content to the current spec.

        Args:
            request: The FastAPI request with YAML content in body.

        Returns:
            Success or error response.
        """
        try:
            content = await request.body()
            yaml_content = content.decode("utf-8")
            data = _spec_mapping(load_spec_yaml(yaml_content))

            # Parse into ProfileSpec
            spec = ProfileSpec.model_validate(data)

            # Update builder state
            builder = get_builder_state()
            builder.spec = spec
            builder.mark_changed()

            return Response(status_code=200, content="YAML applied successfully")

        except HTTPException:
            raise
        except yaml.YAMLError as e:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid YAML syntax: {e}",
            ) from e
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to parse spec: {e}",
            ) from e

    @router.post("/import", response_class=HTMLResponse)
    async def import_yaml(_request: Request, file: UploadFile) -> Response:
        """Import a spec from an uploaded YAML file.

        Args:
            request: The FastAPI request.
            file: Uploaded YAML file.

        Returns:
            Redirect to spec builder on success, or error response.
        """
        if not file.filename or not file.filename.endswith((".yaml", ".yml")):
            raise HTTPException(
                status_code=400,
                detail="File must be a YAML file (.yaml or .yml)",
            )

        try:
            content = await file.read()
            yaml_content = content.decode("utf-8")
            data = _spec_mapping(load_spec_yaml(yaml_content))

            # Either format: metaseed's own, or a LinkML schema.
            spec = profile_from_document(data)

            # Load into builder state. The imported spec is not cloned from a
            # profile template, so clear any previous template_source rather than
            # overloading the (profile, version) tuple with a free-form string.
            builder = get_builder_state()
            builder.spec = spec
            builder.template_source = None
            builder.mark_changed()

            # Redirect to spec builder
            return RedirectResponse(
                url=f"{base_url}{router.prefix}",
                status_code=303,
            )

        except HTTPException:
            raise
        except yaml.YAMLError as e:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid YAML syntax: {e}",
            ) from e
        except Exception as e:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to parse spec: {e}",
            ) from e
