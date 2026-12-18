"""Main page and initialization routes for the Spec Builder.

Handles the index page, new spec creation, cloning templates, and reset.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.loader import SpecLoadError
from metaseed.specs.schema import FieldType
from metaseed.specs.stored import (
    RefusedSpecification,
    refused_user_specification,
    repair_user_specification,
)

from ..helpers.spec_builder_helpers import (
    clone_spec,
    create_empty_spec,
)
from .access import require_spec, spec_in_progress

if TYPE_CHECKING:
    from metaseed.session.spec_builder import SpecBuilderState

    from ..spec_persistence import SpecPersistence


def register_main_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    router: APIRouter,
    templates: Jinja2Templates,
    get_builder_state: Callable[[], SpecBuilderState],
    persistence: SpecPersistence | None = None,
    base_url: str = "",
) -> None:
    """Register main page routes.

    Args:
        router: The APIRouter to add routes to.
        templates: Jinja2Templates instance.
        get_builder_state: Callable to get builder state.
        persistence: Optional persistence interface. If not provided, uses
            FilesystemSpecPersistence for backward compatibility.
        base_url: Base URL prefix for all links (no trailing slash).
    """
    if persistence is None:
        from metaseed.ui.spec_filesystem import FilesystemSpecPersistence

        persistence = FilesystemSpecPersistence()

    def _require_spec() -> SpecBuilderState:
        return require_spec(get_builder_state)

    @router.get("", response_class=HTMLResponse)
    async def spec_builder_index(request: Request) -> HTMLResponse:
        """Render the spec builder main page."""
        builder = get_builder_state()

        if builder.spec is not None:
            return templates.TemplateResponse(
                request,
                "spec_builder/base.html",
                {
                    "spec": builder.spec,
                    "editing_entity": builder.editing_entity,
                    "has_unsaved_changes": builder.has_unsaved_changes,
                    "template_source": builder.template_source,
                    "field_types": [t.value for t in FieldType],
                    "base_url": base_url,
                },
            )

        available_templates = await persistence.list_templates()
        user_specs = await persistence.list_user_specs()
        return templates.TemplateResponse(
            request,
            "spec_builder/start.html",
            {
                "templates": available_templates,
                "user_specs": user_specs,
                "base_url": base_url,
            },
        )

    @router.post("/new", response_class=HTMLResponse)
    async def new_spec(request: Request) -> HTMLResponse:
        """Start a new empty spec."""
        builder = get_builder_state()
        builder.reset()
        builder.spec = create_empty_spec()
        builder.template_source = None

        return templates.TemplateResponse(
            request,
            "spec_builder/base.html",
            {
                "spec": builder.spec,
                "editing_entity": None,
                "has_unsaved_changes": False,
                "template_source": None,
                "field_types": [t.value for t in FieldType],
                "base_url": base_url,
            },
        )

    def _open_in_builder(request: Request, profile: str, version: str) -> HTMLResponse:
        """Open ``profile`` ``version`` in the builder, as the template of a new spec.

        Raises:
            ValueError: If the profile/version cannot be loaded.
        """
        from metaseed.specs.loader import SpecLoader

        builder = get_builder_state()
        spec = clone_spec(profile, version)

        builder.reset()
        builder.spec = spec
        builder.template_source = (profile, version)

        # Load notes if they exist
        loader = SpecLoader()
        spec_path = loader.find_profile_file(version, profile)
        if spec_path:
            notes_path = spec_path.parent / "notes.md"
            if notes_path.exists():
                builder.notes = notes_path.read_text(encoding="utf-8")

        return templates.TemplateResponse(
            request,
            "spec_builder/base.html",
            {
                "spec": builder.spec,
                "editing_entity": None,
                "has_unsaved_changes": False,
                "template_source": builder.template_source,
                "field_types": [t.value for t in FieldType],
                "base_url": base_url,
            },
        )

    def _repair_page(
        request: Request, refused: RefusedSpecification, *, status_code: int = 200
    ) -> HTMLResponse:
        """The page that names why a stored spec is refused and takes its repair."""
        return templates.TemplateResponse(
            request,
            "spec_builder/repair.html",
            {"refused": refused, "base_url": base_url},
            status_code=status_code,
        )

    @router.post("/clone/{profile}/{version}", response_class=HTMLResponse)
    async def clone_template(
        request: Request, profile: str, version: str
    ) -> HTMLResponse:
        """Clone an existing spec as a template.

        A spec of the user's that the current rules refuse opens on its Repair
        page instead (#540): it could not be opened, not even to fix it.
        """
        try:
            return _open_in_builder(request, profile, version)
        except ValueError as e:
            refused = refused_user_specification(profile, version)
            if refused is not None:
                return _repair_page(request, refused)
            raise HTTPException(status_code=404, detail=str(e)) from e

    @router.post("/repair/{profile}/{version}", response_class=HTMLResponse)
    async def repair_spec(
        request: Request,
        profile: str,
        version: str,
        spec_text: Annotated[str, Form()] = "",
    ) -> HTMLResponse:
        """Store a corrected text for a refused spec of the user's, then open it.

        The text is checked as a load checks it before it is written; one that
        still fails is not written, and the page names the next problem.
        """
        try:
            repair_user_specification(profile, version, spec_text)
        except FileNotFoundError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
        except SpecLoadError as e:
            current = refused_user_specification(profile, version)
            path = current.path if current is not None else None
            if path is None:
                raise HTTPException(status_code=404, detail=str(e)) from e
            submitted = RefusedSpecification(profile, version, path, spec_text, str(e))
            return _repair_page(request, submitted, status_code=400)
        return _open_in_builder(request, profile, version)

    @router.post("/reset", response_class=HTMLResponse)
    async def reset_builder(request: Request) -> HTMLResponse:
        """Reset the spec builder to start over."""
        builder = get_builder_state()
        builder.reset()

        available_templates = await persistence.list_templates()
        user_specs = await persistence.list_user_specs()
        return templates.TemplateResponse(
            request,
            "spec_builder/start.html",
            {
                "templates": available_templates,
                "user_specs": user_specs,
                "base_url": base_url,
            },
        )

    @router.get("/select", response_class=HTMLResponse)
    async def select_spec(request: Request) -> HTMLResponse:
        """Show the spec selection page without resetting current work."""
        available_templates = await persistence.list_templates()
        user_specs = await persistence.list_user_specs()
        return templates.TemplateResponse(
            request,
            "spec_builder/start.html",
            {
                "templates": available_templates,
                "user_specs": user_specs,
                "base_url": base_url,
            },
        )

    @router.get("/profile-metadata", response_class=HTMLResponse)
    async def get_profile_metadata_form(request: Request) -> HTMLResponse:
        """Get the profile metadata form."""
        builder = _require_spec()
        return templates.TemplateResponse(
            request,
            "spec_builder/partials/profile_metadata_form.html",
            {"spec": builder.spec},
        )

    @router.post("/profile-metadata", response_class=HTMLResponse)
    async def update_profile_metadata(
        request: Request,
    ) -> HTMLResponse:
        """Update profile metadata."""
        builder = _require_spec()
        spec = spec_in_progress(builder)
        form_data = await request.form()

        def text(field: str) -> str:
            """The field as text, empty for a file upload.

            `form_data.get` returns an UploadFile for a multipart file part;
            casting it to str satisfied the checker and raised AttributeError
            at runtime on `.strip()`.
            """
            value = form_data.get(field, "")
            return value.strip() if isinstance(value, str) else ""

        editor = SpecBuilder(spec)
        # The root first, through the builder that refuses one naming no
        # entity: its refusal then returns before any other edit reaches the
        # draft. It was swallowed, and the form said "Saved" on a root left
        # as it was (#717). An empty root clears it.
        try:
            editor.set_root_entity(text("root_entity"))
        except ValueError as exc:
            return templates.TemplateResponse(
                request,
                "spec_builder/partials/profile_metadata_form.html",
                {"spec": builder.spec, "error": str(exc)},
            )
        editor.set_metadata(
            name=text("name"),
            version=text("version"),
            display_name=text("display_name") or None,
            description=text("description"),
            ontology=text("ontology") or None,
        )
        builder.mark_changed()

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/profile_metadata_form.html",
            {"spec": builder.spec, "success": True},
        )

    @router.get("/notes", response_class=HTMLResponse)
    async def get_notes(request: Request) -> HTMLResponse:
        """Get the notes panel."""
        builder = get_builder_state()
        return templates.TemplateResponse(
            request,
            "spec_builder/partials/notes_panel.html",
            {"notes": builder.notes, "spec": builder.spec},
        )

    @router.post("/notes", response_class=HTMLResponse)
    async def save_notes(request: Request) -> HTMLResponse:
        """Save notes content."""
        builder = get_builder_state()
        form_data = await request.form()
        builder.notes = cast("str", form_data.get("notes", ""))
        builder.mark_changed()

        return templates.TemplateResponse(
            request,
            "spec_builder/partials/notes_panel.html",
            {"notes": builder.notes, "spec": builder.spec, "saved": True},
        )
