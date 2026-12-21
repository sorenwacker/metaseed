"""Main page and initialization routes for the Spec Builder.

Handles the index page, new spec creation, cloning templates, and reset.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from metaseed.specs.loader import SpecLoadError
from metaseed.specs.schema import FieldType
from metaseed.specs.stored import (
    RefusedSpecification,
    refused_user_specification,
    repair_user_specification,
)
from metaseed.web.spec_editor import editor_url

from ..helpers.spec_builder_helpers import (
    create_empty_spec,
)

if TYPE_CHECKING:
    from ..spec_persistence import SpecPersistence
    from .store import SessionDraftStore


def register_main_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    router: APIRouter,
    templates: Jinja2Templates,
    store: SessionDraftStore,
    persistence: SpecPersistence | None = None,
    base_url: str = "",
) -> None:
    """Register main page routes.

    Args:
        router: The APIRouter to add routes to.
        templates: Jinja2Templates instance.
        store: The session's draft, which the editor routes edit too.
        persistence: Optional persistence interface. If not provided, uses
            FilesystemSpecPersistence for backward compatibility.
        base_url: Base URL prefix for all links (no trailing slash).
    """
    if persistence is None:
        from metaseed.ui.spec_filesystem import FilesystemSpecPersistence

        persistence = FilesystemSpecPersistence()

    @router.get("", response_class=HTMLResponse)
    async def spec_builder_index(request: Request) -> HTMLResponse:
        """Render the spec builder main page."""
        builder = store.state()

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
                    "editor_url": editor_url(request, router.prefix),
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
        builder = store.state()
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
                "editor_url": editor_url(request, router.prefix),
            },
        )

    async def _open_in_builder(
        request: Request, profile: str, version: str
    ) -> HTMLResponse:
        """Open ``profile`` ``version`` in the builder, as the template of a new spec.

        Read through the persistence the router was given, spec and notes
        alike (#836).

        Raises:
            FileNotFoundError: If the store cannot load the profile/version.
        """
        builder = store.state()
        spec = await persistence.load_template(profile, version)
        notes = await persistence.load_notes(profile, version)

        builder.reset()
        builder.spec = spec
        builder.template_source = (profile, version)
        if notes is not None:
            builder.notes = notes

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
                "editor_url": editor_url(request, router.prefix),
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
            return await _open_in_builder(request, profile, version)
        except FileNotFoundError as e:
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
        return await _open_in_builder(request, profile, version)

    @router.post("/reset", response_class=HTMLResponse)
    async def reset_builder(request: Request) -> HTMLResponse:
        """Reset the spec builder to start over."""
        builder = store.state()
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
