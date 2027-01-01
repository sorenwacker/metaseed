"""HTMX route handlers for the UI.

Provides FastAPI routes with Jinja2 templates for the HTMX-based interface.

This module assembles routes from domain-specific modules in the routes/ package.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from metaseed.services.terms import TermRouter
    from metaseed.session.dataset_manager import DatasetManagerFactory

    from .spec_persistence import SpecPersistence

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from metaseed.cell_text import join_list
from metaseed.session.datasets import reopen_if_on_version
from metaseed.session.state import AppState
from metaseed.ui_assets import STATIC_DIR, TEMPLATES_DIR
from metaseed.web.standards import profile_display_name

from .dataset_access import resolve_dataset_manager
from .routes import (
    register_api_routes,
    register_core_routes,
    register_entity_crud_routes,
    register_example_routes,
    register_explore_routes,
    register_export_routes,
    register_form_routes,
    register_hub_routes,
    register_import_routes,
    register_nested_routes,
    register_settings_routes,
    register_table_routes,
    register_upgrade_routes,
    register_validation_routes,
)

logger = logging.getLogger(__name__)


def create_app(
    state: AppState | None = None,
    base_url: str = "",
    dataset_factory: DatasetManagerFactory | None = None,
    term_source: TermRouter | None = None,
    spec_persistence: SpecPersistence | None = None,
) -> FastAPI:
    """Create the FastAPI application with HTMX routes.

    Args:
        state: Optional initial state. Creates new state if not provided.
        base_url: Base URL prefix for the application (e.g., "/hub").
            Should not have a trailing slash. Defaults to empty string.
        dataset_factory: Where datasets are stored. ``None`` uses the default
            filesystem repository; a host embedding this app supplies its own
            here instead of monkeypatching ``app.state.dataset_factory``.
        term_source: The term sources the term picker, the term checks and
            the MCP ontology tools ask. ``None`` uses the process's configured
            sources; a host with sources of its own passes its router.
        spec_persistence: Where the Spec Builder lists, opens and saves
            specs. ``None`` uses the user's specs directory.

    Returns:
        Configured FastAPI application.
    """
    from metaseed.agent.mcp.context import session_context
    from metaseed.session.dataset_manager import DatasetManagerFactory

    app = FastAPI(title="Metaseed")

    from .request_guard import LocalRequestGuard

    # No sign-in, so who may send a request is the whole access control.
    app.add_middleware(LocalRequestGuard)

    if state is None:
        state = AppState()

    app.state.ui_state = state
    app.state.base_url = base_url

    from metaseed.settings import Settings

    app.state.settings = Settings()

    # The host's storage wins; the filesystem repository is only the default.
    dataset_factory = dataset_factory or DatasetManagerFactory()
    # The open pages hear every auto-save, whoever composed the factory.
    if dataset_factory.notifier is None:
        from metaseed.ui.websocket import notify_state_changed

        dataset_factory.notifier = notify_state_changed

    # Create MCP context with all dependencies
    from metaseed.services.terms import get_term_source

    # Held for the app's lifetime and read by every route, so the OLS cache
    # and rate limit cover all of them (#697).
    term_source = term_source or get_term_source()
    app.state.term_source = term_source

    def adapter_enabled(key: str) -> bool:
        # Looked up per call, not bound once: the settings the Plugins page
        # writes are whatever app.state.settings holds when the agent asks.
        return bool(app.state.settings.adapter_enabled(key))

    from metaseed.ui.websocket import notify_state_changed

    context = session_context(
        state,
        dataset_factory=dataset_factory,
        notifier=notify_state_changed,
        term_source=term_source,
        adapter_enabled=adapter_enabled,
    )
    # Every route reads the factory from here (resolve_dataset_manager); a
    # ContextVar set in the lifespan is not visible to request handlers.
    app.state.dataset_factory = dataset_factory

    # Install the shared MCP context only once the app starts serving — never at
    # construction. A module-level `app = create_app()` (used by uvicorn) runs at
    # import; doing set_context() there would hijack the standalone MCP server's
    # state simply because something imported `metaseed.ui`.
    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        from metaseed.agent.mcp.server import set_context

        set_context(context)
        yield

    app.router.lifespan_context = _lifespan

    from metaseed import adapters

    # The core's templates first, then each plugin's (ADR 007): a plugin adds
    # pages, it does not replace the core's.
    templates = Jinja2Templates(
        directory=[str(TEMPLATES_DIR), *map(str, adapters.templates_dirs())]
    )

    # Add global template variables
    try:
        from metaseed._version import __version__
    except ImportError:
        __version__ = "0.0.0+unknown"

    templates.env.globals["app_version"] = __version__
    templates.env.globals["base_url"] = base_url
    # The dataset open in this application, for links back to it from a form.
    templates.env.globals["open_dataset"] = lambda: state.dataset_name
    # Pages name a profile as New Dataset does (ui-helpers.md, Naming a profile).
    templates.env.globals["profile_display_name"] = profile_display_name

    def format_display(value: Any) -> str:
        """Format a value for display in table cells."""
        if value is None:
            return ""
        if isinstance(value, list):
            return join_list(value)
        if isinstance(value, str) and value.strip() in ("[]", ""):
            return ""
        return str(value)

    templates.env.filters["display"] = format_display

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def get_state() -> AppState:
        ui_state: AppState = app.state.ui_state
        return ui_state

    def get_base_url() -> str:
        base_url_value: str = app.state.base_url
        return base_url_value

    # Mount spec builder routes
    from .spec_builder import create_spec_builder_router

    def reopen_on_save(profile: str, version: str) -> None:
        # The open dataset keeps the spec it was opened with until reopened.
        state = get_state()
        reopen_if_on_version(resolve_dataset_manager(app, state), profile, version)

    spec_builder_router = create_spec_builder_router(
        templates,
        get_state,
        persistence=spec_persistence,
        base_url=base_url,
        on_saved=reopen_on_save,
    )
    app.include_router(spec_builder_router)

    # Register all route modules
    register_core_routes(app, templates, get_state, base_url=base_url)
    register_form_routes(app, templates, get_state, base_url=base_url)
    register_entity_crud_routes(app, templates, get_state, base_url=base_url)
    register_table_routes(app, templates, get_state)
    register_nested_routes(app, templates, get_state)
    register_export_routes(app, templates, get_state)
    register_import_routes(app, templates, get_state)
    register_upgrade_routes(app, templates, get_state)
    register_validation_routes(app, templates, get_state)
    register_example_routes(app, get_state, base_url=base_url)
    register_api_routes(app, get_state)
    register_explore_routes(app, templates, get_state, base_url=base_url)
    register_settings_routes(app, templates, get_state, base_url=base_url)
    # A plugin adds its pages through its adapter's routes_ref (ADR 007); the
    # core names none of them.
    for info in adapters.available_adapters():
        if info.routes_ref is not None:
            info.resolve_routes()(app, templates, get_state, base_url=base_url)
    register_hub_routes(app, templates, get_state, base_url=base_url)

    from .routes.dcat import register_dcat_routes

    register_dcat_routes(app, get_state)

    return app


app = create_app()


def logged_app() -> FastAPI:
    """The web interface with metaseed's logging, for a server that reloads.

    A reloading uvicorn serves the application from a process of its own, which
    the logging set-up of `run_ui` does not reach; the application would log
    through whatever handler an imported library installed (#910).
    """
    from metaseed.logging import configure_logging

    configure_logging(level="INFO")
    return create_app()


def run_ui(host: str = "127.0.0.1", port: int = 8080, reload: bool = False) -> None:
    """Run the Metaseed web interface.

    Args:
        host: The address to bind to.
        port: The port to bind to.
        reload: Restart the server when a file of the package changes, for
            development.
    """
    from pathlib import Path

    import uvicorn

    from metaseed.logging import configure_logging

    from .request_guard import ALLOWED_HOSTS_VARIABLE, LOOPBACK_HOSTS, host_name

    configure_logging(level="INFO")
    # The address the interface is bound to is one of its own names.
    bound = host_name(f"[{host}]" if ":" in host else host)
    if bound not in LOOPBACK_HOSTS and bound not in ("0.0.0.0", "[::]"):  # noqa: S104 - a wildcard names no host
        listed = os.environ.get(ALLOWED_HOSTS_VARIABLE, "")
        os.environ[ALLOWED_HOSTS_VARIABLE] = ",".join(filter(None, [listed, bound]))
    logger.info("Starting Metaseed UI at http://%s:%d", host, port)
    if reload:
        # Only the package is watched: the working tree of a checkout holds
        # hundreds of megabytes the watcher would scan.
        uvicorn.run(
            "metaseed.ui.app:logged_app",
            factory=True,
            host=host,
            port=port,
            reload=True,
            reload_dirs=[str(Path(__file__).resolve().parent.parent)],
        )
    else:
        uvicorn.run(app, host=host, port=port)
