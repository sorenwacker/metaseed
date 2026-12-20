"""The editor's profile metadata routes: the name, version, description, ontology and root."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from metaseed.specs.builder import validate_profile_name
from metaseed.specs.versioning import check_profile_version

from .editor import Editor

_FORM = "spec_builder/partials/profile_metadata_form.html"


def register_profile_routes(router: APIRouter, editor: Editor) -> None:
    """Register the profile metadata routes on ``router``."""

    @router.get("/profile-metadata", response_class=HTMLResponse)
    async def get_profile_metadata_form(request: Request) -> HTMLResponse:
        """Get the profile metadata form."""
        builder = await editor.open(request)
        return editor.render(request, _FORM, {"spec": builder.spec})

    @router.post("/profile-metadata", response_class=HTMLResponse)
    async def update_profile_metadata(request: Request) -> HTMLResponse:
        """Change the profile metadata, all or none."""
        builder = await editor.open(request)
        form_data = await request.form()

        def text(field: str) -> str:
            """The field as text, empty for a file upload.

            `form_data.get` returns an UploadFile for a multipart file part;
            casting it to str satisfied the checker and raised AttributeError
            at runtime on `.strip()`.
            """
            value = form_data.get(field, "")
            return value.strip() if isinstance(value, str) else ""

        # set_metadata accepts any version and validate() reports a bad one,
        # so an agent's draft stays editable; a form refuses it here, since a
        # stored "v1.0" made the draft fail to load.
        version = text("version")
        problem = validate_profile_name(text("name")) or check_profile_version(version)
        if problem is not None:
            return editor.render(
                request, _FORM, {"spec": builder.spec, "error": problem}
            )
        try:
            with editor.editing(builder) as spec:
                spec.set_metadata(
                    name=text("name"),
                    version=version,
                    display_name=text("display_name") or None,
                    description=text("description"),
                    ontology=text("ontology") or None,
                )
                # Refuses a root naming no entity; an empty one clears it.
                spec.set_root_entity(text("root_entity"))
        except ValueError as exc:
            return editor.render(
                request, _FORM, {"spec": builder.spec, "error": str(exc)}
            )

        await editor.commit(request, builder)
        return editor.render(request, _FORM, {"spec": builder.spec, "success": True})
