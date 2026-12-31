"""Upgrading the open dataset to a newer version of its profile.

The toolbar's **Upgrade to v<version>** asks ``GET /dataset/{name}/upgrade`` for
the dialog that says what the upgrade changes, and the dialog's **Upgrade**
posts to the same path. Both act through :mod:`metaseed.upgrade`, as
``metaseed dataset upgrade`` does (docs/specification/system-specification.md,
*Upgrading a dataset to a newer version*).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from metaseed.session.datasets import plan_saved_dataset_upgrade, upgrade_saved_dataset
from metaseed.ui.dataset_access import resolve_dataset_manager
from metaseed.upgrade import newer_versions
from metaseed.web.standards import profile_display_name

from .import_export import adapter_switch

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI
    from fastapi.templating import Jinja2Templates

    from metaseed.session.state import AppState


def register_upgrade_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register the upgrade dialog and the upgrade itself.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
    """

    def open_state(name: str) -> AppState:
        state = get_state()
        if state.dataset_name != name:
            # A page left open on another dataset would upgrade this one.
            raise HTTPException(
                status_code=409,
                detail="That is not the open dataset; reload the page.",
            )
        return state

    @app.get("/dataset/{name}/upgrade", response_class=HTMLResponse)
    async def upgrade_dialog(request: Request, name: str, to: str = "") -> HTMLResponse:
        """What upgrading the open dataset changes, before anything is written."""
        state = open_state(name)
        manager = resolve_dataset_manager(app, state)
        current = manager.repository.load(name).version
        newer = newer_versions(state.profile, current)
        if not newer:
            raise HTTPException(
                status_code=409, detail="The dataset is on the newest version."
            )
        try:
            plan = plan_saved_dataset_upgrade(
                manager,
                name,
                to or newer[-1],
                app.state.term_source,
                adapter_switch(request),
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None
        response: HTMLResponse = templates.TemplateResponse(
            request,
            "partials/upgrade_dialog.html",
            {"plan": plan, "dataset": name},
        )
        return response

    @app.post("/dataset/{name}/upgrade", response_class=HTMLResponse)
    async def upgrade(request: Request, name: str, to: str = Form(...)) -> HTMLResponse:
        """Upgrade the open dataset in place and reopen it on the newer version."""
        state = open_state(name)
        try:
            plan = upgrade_saved_dataset(
                resolve_dataset_manager(app, state),
                name,
                to,
                app.state.term_source,
                adapter_switch(request),
            )
        except ValueError as exc:
            message, kind = f"Not upgraded: {exc}", "error"
        else:
            label = profile_display_name(plan.profile, plan.to_version)
            message, kind = f"Upgraded {name} to {label} {plan.to_version}", "success"
        response: HTMLResponse = templates.TemplateResponse(
            request,
            "components/notification.html",
            {"type": kind, "message": message},
        )
        if kind == "success":
            # The forms, tables and toolbar change with the version.
            response.headers["HX-Trigger"] = "refreshPage"
        return response
