"""The Spec Builder's save, delete and import routes, which go through ``SpecPersistence``."""

from __future__ import annotations

from typing import TYPE_CHECKING

import yaml
from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.linkml import profile_from_document
from metaseed.specs.spec_yaml import load_spec_yaml
from metaseed.web.spec_editor.editor import spec_in_progress
from metaseed.web.spec_editor.routes_export import spec_mapping

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..spec_persistence import SpecPersistence
    from .store import SessionDraftStore


def register_export_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    router: APIRouter,
    templates: Jinja2Templates,
    store: SessionDraftStore,
    persistence: SpecPersistence | None = None,
    base_url: str = "",
    on_saved: Callable[[str, str], None] | None = None,
) -> None:
    """Register export and save routes.

    Args:
        router: The APIRouter to add routes to.
        templates: Jinja2Templates instance.
        store: The session's draft.
        persistence: Optional persistence interface. If not provided, uses
            FilesystemSpecPersistence for backward compatibility.
        on_saved: Called with the name and version of each specification
            saved, for the host to bring what uses it up to date.
    """
    if persistence is None:
        from metaseed.ui.spec_filesystem import FilesystemSpecPersistence

        persistence = FilesystemSpecPersistence()

    @router.post("/save", response_class=HTMLResponse)
    async def save_to_filesystem(request: Request) -> HTMLResponse:
        """Save the spec to the specs directory."""
        builder = store.state()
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
            await persistence.save(spec, notes=builder.notes)

            builder.mark_saved()
            if on_saved is not None:
                on_saved(spec.name, spec.version)
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/save_result.html",
                {
                    "success": True,
                    "label": spec.display_name or spec.name,
                    "version": spec.version,
                },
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
            data = spec_mapping(load_spec_yaml(yaml_content))

            # Either format: metaseed's own, or a LinkML schema.
            spec = profile_from_document(data)

            # Load into builder state. The imported spec is not cloned from a
            # profile template, so clear any previous template_source rather than
            # overloading the (profile, version) tuple with a free-form string.
            builder = store.state()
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
