"""Example loading routes.

Provides routes for loading example data into the application.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import RedirectResponse

from metaseed.examples import ExampleError, example_exists, read_example
from metaseed.profiles import ProfileFactory

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from ..state import AppState

UI_DIR = Path(__file__).parent.parent


def register_example_routes(
    app: FastAPI,
    get_state: Callable[[], AppState],
    base_url: str = "",
) -> None:
    """Register example loading routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        get_state: Callable returning AppState.
        base_url: URL prefix the app is mounted under (e.g. "/hub");
            redirects must carry it or they escape the mount.
    """

    @app.post("/load-example/{profile_name}/{version}")
    async def load_example(profile_name: str, version: str) -> RedirectResponse:
        """Load example data for a profile version."""
        state = get_state()
        profile_factory = ProfileFactory()

        if profile_name not in profile_factory.list_profiles():
            raise HTTPException(
                status_code=400, detail=f"Unknown profile: {profile_name}"
            )

        if not example_exists(profile_name, version):
            raise HTTPException(
                status_code=404,
                detail=f"No example available for {profile_name} v{version}",
            )
        try:
            example = read_example(profile_name, version)
        except ExampleError as e:
            raise HTTPException(status_code=500, detail=str(e)) from e

        # Only now, with the spec loaded and the example valid, is the session
        # replaced: a failure above leaves the user's unsaved entities in place.
        state.reset()
        state.profile = profile_name
        state.version = version
        state.facade = None
        facade = state.get_or_create_facade()

        # The library loads the document — root and every nested entity, owned
        # children only where the profile declares containment. This route used
        # to walk it itself, which is why a consumer of the library could not
        # load an example the application could (#246).
        facade.load_nested(example.document, example.root_entity)
        roots = facade.get_roots()
        state.editing_node_id = roots[0].id if roots else None

        # Persist the loaded example as a named dataset and open its edit view.
        # The datasets overview at "/" does not render in-memory state, so a bare
        # redirect there would leave the freshly loaded example invisible.
        from metaseed.repositories.dataset_repository import free_dataset_name

        from ..datasets import (
            list_datasets,
            save_dataset,
            set_current_dataset_name,
        )

        # Dataset names allow only alphanumerics, hyphens and underscores, so the
        # version's dots must be normalised (e.g. "1.0" -> "1_0").
        safe_version = version.replace(".", "_")
        # Loaded again, after the user changed the first one, the example gets
        # the next free name rather than replacing their work (#656).
        dataset_name = free_dataset_name(
            f"{profile_name}-{safe_version}-example",
            (d["name"] for d in list_datasets()),
        )
        save_dataset(state, dataset_name)
        set_current_dataset_name(state, dataset_name)

        return RedirectResponse(
            url=f"{base_url}/dataset/{quote(dataset_name, safe='')}/edit",
            status_code=303,
        )
