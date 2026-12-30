"""Core routes for app setup, home, and profile selection.

Provides the main page and shared helper functions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from metaseed import adapters
from metaseed.profiles import ProfileFactory
from metaseed.specs.loader import SpecLoader, SpecLoadError
from metaseed.specs.stored import refused_user_specification
from metaseed.ui.dataset_access import resolve_dataset_manager
from metaseed.wording import count_of

from .hub import hub_configured

#: Datasets the overview lists on one page.
DATASETS_PER_PAGE = 24

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from metaseed.session.state import AppState
    from metaseed.settings import Settings


def _example_versions(profile_name: str, versions: list[str]) -> list[str]:
    """Versions of a profile that ship a loadable example dataset.

    Used to show the "Load Example" link only where an example file actually
    exists, so it does not 404 for profiles/versions without one.
    """
    from metaseed.examples import example_exists

    return [v for v in versions if example_exists(profile_name, v)]


def get_profile_display_info(factory: ProfileFactory) -> list[dict[str, Any]]:
    """Get display information for all available profiles.

    Reads metadata from profile.yaml files.

    Args:
        factory: ProfileFactory instance.

    Returns:
        List of profile info dicts with name, display_name, description,
        root_entity, versions, and example_versions (versions with an example).
    """
    profiles: list[dict[str, Any]] = []
    for name in factory.list_profiles():
        loader = SpecLoader(profile=name)
        versions = loader.list_versions(name)
        if not versions:
            continue

        latest_version = versions[-1]
        example_versions = _example_versions(name, versions)
        # Show newest version first in the picker.
        display_versions = list(reversed(versions))
        try:
            profile_spec = loader.load_profile(latest_version, name)
            profiles.append(
                {
                    "name": name,
                    "display_name": profile_spec.display_name or name,
                    "description": (
                        profile_spec.description or f"{name} metadata profile."
                    ),
                    "root_entity": profile_spec.root_entity,
                    "versions": display_versions,
                    "latest_version": latest_version,
                    "example_versions": example_versions,
                }
            )
        except SpecLoadError:
            profiles.append(
                {
                    "name": name,
                    "display_name": name,
                    "description": f"{name} metadata profile.",
                    "root_entity": "Investigation",
                    "versions": display_versions,
                    "latest_version": latest_version,
                    "example_versions": example_versions,
                }
            )
    return profiles


def profile_select_context(request: Request, base_url: str) -> dict[str, Any]:
    """What the new-dataset profile picker renders with, wherever it is shown.

    Args:
        request: The request being answered, for the app's adapter switch.
        base_url: The prefix the app is mounted under, for the picker's links.
    """
    from .import_export import adapter_switch, import_options

    return {
        "profiles": get_profile_display_info(ProfileFactory()),
        "import_options": import_options(adapter_switch(request)),
        "base_url": base_url,
    }


def dataset_name_step_context(
    profile: str, version: str, base_url: str
) -> dict[str, Any] | None:
    """What the *Name your dataset* step renders with; ``None`` for an unknown choice.

    Args:
        profile: The chosen standard.
        version: The chosen version of it.
        base_url: The prefix the app is mounted under.
    """
    chosen = next(
        (p for p in get_profile_display_info(ProfileFactory()) if p["name"] == profile),
        None,
    )
    if chosen is None or version not in chosen["versions"]:
        return None
    return {"profile": chosen, "version": version, "base_url": base_url}


def _open_dataset(manager: Any, state: Any, name: str) -> str | None:
    """Load dataset ``name`` as the open one; the warning a lossy load earns.

    Raises:
        HTTPException: 404 when no dataset has that name.
    """
    try:
        loaded = manager.load_dataset(name)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail=f"Dataset not found: {name}"
        ) from None

    state.dataset_name = name
    state.editing_node_id = None
    warnings = []
    if loaded.skipped_count:
        total = loaded.entity_count + loaded.skipped_count
        warnings.append(
            f"{loaded.skipped_count} of {count_of(total, 'entity', 'entities')} could not be "
            f"loaded: {'; '.join(sorted(set(state.unplaced))[:5])}. Saving "
            "would delete them from the file, so changes to this dataset are "
            "not saved."
        )
    if loaded.undeclared:
        fields = ", ".join(f"{key} ({n})" for key, n in loaded.undeclared.items())
        warnings.append(
            f"{sum(loaded.undeclared.values())} stored values are under fields "
            f"{loaded.profile} {loaded.version} does not define: {fields}. They "
            "are kept; Validate lists them, and each entity's form can remove them."
        )
    return " ".join(warnings) or None


def _missing_profile(datasets: list[Any], name: str | None) -> str | None:
    """Why dataset ``name`` cannot be opened here, or None if it can.

    Checked before loading: a load clears the open dataset first and only then
    fails on the absent specification.
    """
    info = next((d for d in datasets if d.name == name), None)
    if info is None or not info.version:
        return None
    profile, version = info.profile, info.version
    try:
        installed = SpecLoader(profile=profile).list_versions(profile)
    except SpecLoadError:
        installed = []
    if version in installed:
        return None
    have = ", ".join(installed) if installed else "none"
    return (
        f"{name} uses the profile {profile} {version}, which is not installed here. "
        f"Installed versions of {profile}: {have}."
    )


@dataclass(frozen=True)
class RefusedProfile:
    """Why a dataset cannot be opened: the current rules refuse its specification.

    Attributes:
        message: The notice, naming the dataset, the specification and the problem.
        profile: The specification's name.
        version: Its version.
        repairable: Whether it is one of the user's own, which the Repair page
            edits; a shipped profile is not repaired there.
    """

    message: str
    profile: str
    version: str
    repairable: bool


def _refused_profile(datasets: list[Any], name: str | None) -> RefusedProfile | None:
    """The refused specification that keeps dataset ``name`` from opening, if any.

    Checked before loading, like :func:`_missing_profile`; a load that passes
    is a cache hit, so the check costs nothing when the specification loads.
    """
    info = next((d for d in datasets if d.name == name), None)
    if info is None or not info.version:
        return None
    try:
        SpecLoader(profile=info.profile).load_profile(info.version)
    except SpecLoadError as error:
        problem = str(error)
    else:
        return None
    return RefusedProfile(
        message=(
            f"{name} uses the specification {info.profile} {info.version}, which "
            f"the current rules refuse: {problem}"
        ),
        profile=info.profile,
        version=info.version,
        repairable=refused_user_specification(info.profile, info.version) is not None,
    )


def register_core_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
    base_url: str = "",
) -> None:
    """Register core routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
        base_url: Base URL prefix for the application (e.g., "/hub").
            Should not have a trailing slash. Defaults to empty string.
    """

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        """Render the datasets list page."""
        return _datasets_page(request, profile_missing=None)

    def _datasets_page(
        request: Request,
        profile_missing: str | None,
        profile_refused: RefusedProfile | None = None,
    ) -> HTMLResponse:
        """The datasets list, with a notice when a dataset could not be opened."""
        state = get_state()
        manager = resolve_dataset_manager(app, state)
        datasets = manager.list_datasets()

        # Searched and paged here, not on the page: a filter that hides cards
        # cannot find a dataset beyond the ones the page holds.
        query = request.query_params.get("q", "").strip()
        wanted = query.lower()
        matching = [
            d
            for d in datasets
            if not wanted
            or wanted in d.name.lower()
            or wanted in f"{d.profile} {d.version}".lower()
        ]
        pages = max(1, -(-len(matching) // DATASETS_PER_PAGE))
        try:
            page = min(max(int(request.query_params.get("page", "1")), 1), pages)
        except ValueError:
            page = 1
        shown = matching[(page - 1) * DATASETS_PER_PAGE : page * DATASETS_PER_PAGE]

        return templates.TemplateResponse(
            request,
            "base.html",
            {
                "datasets": [
                    {
                        "name": d.name,
                        "profile": d.profile,
                        "version": d.version,
                        "entity_count": d.entity_count,
                        "modified": d.modified,
                        "created": d.created,
                        "hub": d.hub,
                    }
                    for d in shown
                ],
                "page_title": "Datasets",
                "has_datasets": bool(datasets),
                "profile_missing": profile_missing,
                "profile_refused": profile_refused,
                "query": query,
                "page": page,
                "pages": pages,
                "matching": len(matching),
                # The open dataset's bar, with the facts its own page shows.
                **(
                    dataset_bar_context(request, state, state.dataset_name, base_url)
                    if state.dataset_name
                    else {"current_dataset": None}
                ),
                "base_url": base_url,
                "hub_enabled": hub_configured(request.app.state.settings),
            },
        )

    @app.get("/dataset/{name}/edit", response_class=HTMLResponse)
    async def edit_dataset(request: Request, name: str) -> HTMLResponse:
        """Edit a specific dataset."""
        state = get_state()
        manager = resolve_dataset_manager(app, state)

        # The state's pointer says which dataset is open. The manager's own can
        # name another one once the MCP load tool, through a fresh manager, has
        # moved the state on; trusting it here skipped the load and showed the
        # page for one dataset over the records of another.
        already_open = state.dataset_name == name
        missing = not already_open and _missing_profile(manager.list_datasets(), name)
        if missing:
            # Rendered, not redirected: the dataset already open stays open,
            # and nothing from the request goes into a URL.
            return _datasets_page(request, profile_missing=missing)
        refused = (
            None if already_open else _refused_profile(manager.list_datasets(), name)
        )
        if refused:
            return _datasets_page(
                request, profile_missing=None, profile_refused=refused
            )
        load_warning = None if already_open else _open_dataset(manager, state, name)

        from .import_export import adapter_switch, import_options_for_profile

        profile_factory = ProfileFactory()

        editing_node = None
        if state.editing_node_id:
            editing_node = state.nodes_by_id.get(state.editing_node_id)

        return templates.TemplateResponse(
            request,
            "base.html",
            {
                **dataset_bar_context(request, state, name, base_url),
                "page_title": name,
                "profiles": profile_factory.list_profiles(),
                "dataset_load_warning": load_warning,
                "root_types": state.get_root_entity_types()[:3],
                "editing_node_id": state.editing_node_id,
                "editing_node_type": (
                    editing_node.entity_type if editing_node else None
                ),
                "import_options": import_options_for_profile(
                    state.profile, adapter_switch(request)
                ),
            },
        )

    _register_dataset_bar(app, templates, get_state, base_url)

    @app.get("/graph", response_class=HTMLResponse)
    async def graph_window(request: Request) -> HTMLResponse:
        """The open dataset's graph alone, for a second window or screen."""
        name = get_state().dataset_name
        return templates.TemplateResponse(
            request,
            "base.html",
            {
                "standalone_graph": True,
                "page_title": f"Graph of {name}" if name else "Graph",
                "base_url": base_url,
                "export_options": [],
            },
        )

    @app.get("/new-dataset", response_class=HTMLResponse)
    async def new_dataset(request: Request) -> HTMLResponse:
        """Show the new dataset / profile selection screen."""
        return templates.TemplateResponse(
            request,
            "partials/profile_select.html",
            profile_select_context(request, base_url),
        )

    @app.get("/new-dataset/name", response_class=HTMLResponse)
    async def new_dataset_name(
        request: Request, profile: str, version: str
    ) -> HTMLResponse:
        """The second step of New Dataset: name the dataset of the chosen standard."""
        context = dataset_name_step_context(profile, version, base_url)
        if context is None:
            raise HTTPException(
                status_code=404, detail=f"No profile {profile} version {version}"
            )
        return templates.TemplateResponse(
            request, "partials/dataset_name.html", context
        )

    @app.post("/reset", response_class=HTMLResponse)
    async def reset_state() -> HTMLResponse:
        """Reset all application state. Used for testing.

        Clears in-memory state and the open dataset, so a reset returns to a
        clean, empty datasets overview.
        """
        get_state().reset()
        return HTMLResponse(content="OK")


def dataset_bar_context(
    request: Request, state: AppState, name: str, base_url: str
) -> dict[str, Any]:
    """What partials/dataset_toolbar.html draws for the open dataset.

    Args:
        request: The request being answered, for the app's adapter switch.
        state: The application state with the dataset open.
        name: The open dataset's name.
        base_url: Base URL prefix for the application.

    Returns:
        The template context of the toolbar.
    """
    from .import_export import adapter_switch, export_options_for_profile

    return {
        "current_dataset": name,
        "current_profile": state.profile,
        "version": state.get_or_create_client().version,
        "tree_nodes": state.get_tree_data(),
        "export_options": export_options_for_profile(
            state.profile, adapter_switch(request)
        ),
        "adapter_pages": adapter_pages(request.app.state.settings),
        "base_url": base_url,
    }


def adapter_pages(settings: Settings) -> list[dict[str, str]]:
    """``[{key, name, path}]`` of the plugin pages the toolbar links.

    A plugin's page (``AdapterInfo.action_path``) once the plugin is enabled
    and, when it takes configuration, configured on the Plugins page: the
    SEEK page needs the instance it pushes to. The page was reachable only
    from the Plugins page, so nothing on a dataset said it could be pushed.
    """
    return [
        {"key": info.key, "name": info.name, "path": info.action_path}
        for info in adapters.all_adapters()
        if info.action_path
        and settings.adapter_enabled(info.key)
        and (not info.config_fields or settings.get_adapter_config(info.key))
    ]


def _register_dataset_bar(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
    base_url: str,
) -> None:
    """Register the route a page drawn before its dataset existed loads the toolbar from."""

    @app.get("/dataset-bar", response_class=HTMLResponse)
    async def dataset_bar(request: Request) -> Response:
        """The open dataset's toolbar, for a page drawn before the dataset existed.

        New Dataset opens the first form without a page load; the page's slot
        fetches this on the first ``entityCreated`` and replaces itself with it.
        With no dataset open, 204 leaves the slot for the next record.
        """

        state = get_state()
        name = state.dataset_name
        if not name:
            return Response(status_code=204)
        return templates.TemplateResponse(
            request,
            "partials/dataset_toolbar.html",
            dataset_bar_context(request, state, name, base_url),
        )
