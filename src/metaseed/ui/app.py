"""HTMX route handlers for the UI.

Provides FastAPI routes with Jinja2 templates for the HTMX-based interface.

This module assembles routes from domain-specific modules in the routes/ package.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from metaseed.services.terms import TermRouter
    from metaseed.session.dataset_manager import DatasetManagerFactory

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from metaseed.session.state import AppState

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
    register_validation_routes,
)

logger = logging.getLogger(__name__)

UI_DIR = Path(__file__).parent
TEMPLATES_DIR = UI_DIR / "templates"
STATIC_DIR = UI_DIR / "static"


def create_app(
    state: AppState | None = None,
    base_url: str = "",
    dataset_factory: DatasetManagerFactory | None = None,
    term_source: TermRouter | None = None,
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

    Returns:
        Configured FastAPI application.
    """
    from metaseed.agent.mcp.context import MCPContext
    from metaseed.repositories.memory import MemoryEntityRepository
    from metaseed.session.dataset_manager import DatasetManagerFactory
    from metaseed.session.entities import EntityService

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

    # Create entity service factory that always uses current facade
    def get_entity_service() -> EntityService:
        from metaseed.ui.websocket import notify_state_changed

        return EntityService(
            MemoryEntityRepository(
                state, on_change=lambda s: dataset_factory.get_manager(s).auto_save()
            ),
            notifier=notify_state_changed,
        )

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

    context = MCPContext(
        state=state,
        get_entity_service=get_entity_service,
        dataset_factory=dataset_factory,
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
    # The browser checks a profile version against the library's own rule; an
    # HTML pattern is anchored implicitly, so the anchors are left off.
    from metaseed.specs.versioning import PROFILE_VERSION_PATTERN

    templates.env.globals["profile_version_pattern"] = (
        PROFILE_VERSION_PATTERN.pattern.strip("^$")
    )

    def format_display(value: Any) -> str:
        """Format a value for display in table cells."""
        if value is None:
            return ""
        if isinstance(value, list):
            return ", ".join(str(v) for v in value if v)
        if isinstance(value, str) and value.strip() in ("[]", ""):
            return ""
        return str(value)

    templates.env.filters["display"] = format_display
    # The Spec Builder diagram's data, as its refresh route returns it (#750).
    from metaseed.ui.helpers.spec_builder_helpers import diagram_entities

    templates.env.filters["diagram_entities"] = diagram_entities

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def get_state() -> AppState:
        ui_state: AppState = app.state.ui_state
        return ui_state

    def get_base_url() -> str:
        base_url_value: str = app.state.base_url
        return base_url_value

    # Mount spec builder routes
    from .spec_builder import create_spec_builder_router

    spec_builder_router = create_spec_builder_router(
        templates, get_state, base_url=base_url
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


def run_ui(host: str = "127.0.0.1", port: int = 8080) -> None:
    """Run the Metaseed web interface."""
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
    uvicorn.run(app, host=host, port=port)
