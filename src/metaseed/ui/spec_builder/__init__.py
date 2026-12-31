"""The Spec Builder of metaseed's web interface.

It mounts the editor of :mod:`metaseed.web.spec_editor` over the session's one
draft (:class:`~metaseed.ui.spec_builder.store.SessionDraftStore`), and adds
what a host decides itself: the start page, new, clone, repair, reset, save,
delete and import.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from fastapi import APIRouter
from fastapi.templating import Jinja2Templates

from metaseed.web.spec_editor import create_spec_editor_router

from .routes_export import register_export_routes
from .routes_main import register_main_routes
from .store import SessionDraftStore

if TYPE_CHECKING:
    from metaseed.session.state import AppState

    from ..spec_persistence import SpecPersistence

__all__ = ["create_spec_builder_router"]

PREFIX = "/spec-builder"


def create_spec_builder_router(
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
    persistence: SpecPersistence | None = None,
    base_url: str = "",
    on_saved: Callable[[str, str], None] | None = None,
) -> APIRouter:
    """The Spec Builder's routes: the shared editor, and the draft's lifecycle.

    Args:
        templates: Jinja2Templates instance.
        get_state: Returns the interface's ``AppState``, which holds the draft.
        persistence: Where specs are read and saved; the user's specs
            directory (``FilesystemSpecPersistence``) when omitted.
        base_url: Base URL prefix for all links (no trailing slash).
        on_saved: Called with the name and version of each specification
            **Save** writes, so the host can reopen a dataset open on it.

    Returns:
        A router with every Spec Builder route.
    """
    store = SessionDraftStore(get_state)
    lifecycle = APIRouter(prefix=PREFIX, tags=["spec-builder"])
    register_main_routes(lifecycle, templates, store, persistence, base_url)
    register_export_routes(
        lifecycle, templates, store, persistence, base_url, on_saved=on_saved
    )
    # The editor gets the whole prefix, not a place inside the lifecycle
    # router: its partials post back under the prefix it was given.
    router = APIRouter()
    router.include_router(lifecycle)
    router.include_router(create_spec_editor_router(templates, store, prefix=PREFIX))
    return router
