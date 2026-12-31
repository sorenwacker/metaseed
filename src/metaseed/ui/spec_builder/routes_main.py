"""Main page and initialization routes for the Spec Builder.

Handles the index page, new spec creation, cloning templates, and reset.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from metaseed.specs.loader import SpecLoadError
from metaseed.specs.stored import (
    RefusedSpecification,
    refused_user_specification,
    repair_user_specification,
)
from metaseed.web.spec_editor import page_context

from ..helpers.spec_builder_helpers import (
    create_empty_spec,
)

if TYPE_CHECKING:
    from metaseed.session.spec_builder import SpecBuilderState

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

    def _page(request: Request, builder: SpecBuilderState) -> dict[str, Any]:
        """The builder page's context: the editor frame's, and this app's base URL."""
        context = page_context(
            request, router.prefix, builder, static_url=f"{base_url}/static"
        )
        context["base_url"] = base_url
        # One of the user's own specifications, still under its name: Save
        # stores it again, so the note says Editing, not Cloned from.
        source = builder.template_source
        context["editing_own"] = (
            source is not None
            and builder.spec is not None
            and builder.spec.name == source[0]
            and not persistence.is_builtin_name(source[0])
        )
        return context

    @router.get("", response_class=HTMLResponse)
    async def spec_builder_index(request: Request) -> HTMLResponse:
        """Render the spec builder main page."""
        builder = store.state()

        if builder.spec is not None:
            return templates.TemplateResponse(
                request,
                "spec_builder/base.html",
                _page(request, builder),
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

    @router.get("/status", response_class=HTMLResponse)
    async def spec_status(request: Request) -> HTMLResponse:
        """The header's name and unsaved mark, redrawn after every write."""
        builder = store.state()
        return templates.TemplateResponse(
            request,
            "spec_builder/spec_status.html",
            {
                "spec": builder.spec,
                "has_unsaved_changes": builder.has_unsaved_changes,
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
            _page(request, builder),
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
            _page(request, builder),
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
