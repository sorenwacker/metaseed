"""Import and export routes for data transfer.

Provides routes for exporting entity data to Excel and importing a dataset
from an uploaded JSON file.
"""

from __future__ import annotations

import json
import zipfile
from io import BytesIO
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from fastapi import Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, StreamingResponse
from starlette.requests import Request

from metaseed import adapters
from metaseed.session.datasets import (
    MAX_IMPORTED_AT_ONCE,
    import_as_new_dataset,
    import_file_as_new_dataset,
    import_file_into_dataset,
    import_from_source,
    read_dataset_file,
)
from metaseed.ui.dataset_access import resolve_dataset_manager
from metaseed.web.downloads import attachment_headers
from metaseed.wording import count_of

from ..services.export import export_to_bytes

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI
    from fastapi.templating import Jinja2Templates

    from metaseed.session.state import AppState


# Media types of the files an export writes, by suffix; anything else is text.
_MEDIA_TYPES = {
    ".ttl": "text/turtle",
    ".jsonld": "application/ld+json",
    ".json": "application/json",
    ".xml": "application/xml",
    ".tsv": "text/tab-separated-values",
}


def _media_type(name: str) -> str:
    """The media type a downloaded export file is served with."""
    return _MEDIA_TYPES.get(PurePosixPath(name).suffix, "text/plain")


def adapter_switch(request: Request) -> adapters.AdapterSwitch:
    """The enable switch of the app serving ``request``.

    Every adapter lookup of the web interface passes it, so an adapter turned
    off on the Plugins page offers nothing here (#798).
    """
    switch: adapters.AdapterSwitch = request.app.state.settings.adapter_enabled
    return switch


def export_options_for_profile(
    profile: str, enabled: adapters.AdapterSwitch
) -> list[dict[str, str]]:
    """Return ``[{key, label, surface}]`` adapter-export options for a profile.

    Derived from the adapter registry (:mod:`metaseed.adapters`) — the
    ``export``-kind actions — so a new exporter is offered in the UI by declaring
    it there, not by editing this route. ``surface`` lets the template group the
    buttons.

    Args:
        profile: The open dataset's profile.
        enabled: The app's enable switch (:func:`adapter_switch`).
    """
    return [
        {"key": action.key, "label": action.label, "surface": action.surface}
        for action in adapters.actions_for_profile(
            profile, kind="export", enabled=enabled
        )
    ]


def import_options_for_profile(
    profile: str, enabled: adapters.AdapterSwitch
) -> list[dict[str, str]]:
    """Return ``[{key, label, input_label, input_placeholder}]`` for a profile.

    The counterpart of :func:`export_options_for_profile`: the ``import``-kind
    actions on the ``import-menu`` surface, so a new importer appears in the UI
    by declaring itself in :mod:`metaseed.adapters`. The wording travels with the
    action because what the field wants differs — an accession for the archives,
    a server URL for BrAPI — and the template must not hard-code either.

    Args:
        profile: The open dataset's profile.
        enabled: The app's enable switch (:func:`adapter_switch`).
    """
    return [
        {
            "key": action.key,
            "label": action.label,
            "input_label": action.input_label,
            "input_placeholder": action.input_placeholder,
        }
        for action in adapters.actions_for_profile(
            profile, kind="import", surface="import-menu", enabled=enabled
        )
    ]


def import_options(enabled: adapters.AdapterSwitch) -> list[dict[str, str]]:
    """Every installed and enabled importer, for the New Dataset screen.

    One entry per profile an installed adapter imports into, so a plugin that
    declares an ``import`` action on the ``import-menu`` surface gets its
    button there without a template change.

    Args:
        enabled: The app's enable switch (:func:`adapter_switch`).
    """
    options = []
    for profile in adapters.importable_profiles(enabled=enabled):
        action = adapters.import_action_for_profile(profile, enabled=enabled)
        if action is not None:
            options.append(
                {
                    "key": action.key,
                    "profile": profile,
                    "label": action.label,
                    "input_label": action.input_label,
                    "input_placeholder": action.input_placeholder,
                }
            )
    return options


def _refuse_without_an_open_dataset(state: AppState) -> None:
    """Refuse a dataset's download while no dataset is open.

    With none open the session holds an empty client of the default profile,
    and a page left open across a restart offered its export: the download was
    an empty workbook named after no dataset.

    Raises:
        HTTPException: 409 when no dataset is open.
    """
    if not state.dataset_name:
        raise HTTPException(status_code=409, detail="No dataset is open")


def register_export_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register export routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance (unused, kept for API consistency).
        get_state: Callable returning AppState.
    """

    _new_dataset_import_route(app, templates, get_state)

    @app.get("/export")
    async def export_excel(_request: Request) -> StreamingResponse:
        """Export current entity data to Excel file."""
        state = get_state()
        _refuse_without_an_open_dataset(state)

        output = export_to_bytes(state)
        filename = state.get_or_create_client().export_filename("xlsx")

        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers=attachment_headers(filename),
        )

    @app.get("/export/adapter/{fmt}")
    async def export_adapter(fmt: str, request: Request) -> StreamingResponse:
        """Export the current dataset via an adapter: one file as itself, several as a zip."""
        action = adapters.find_action(fmt)
        if action is None or action.kind != "export":
            raise HTTPException(status_code=404, detail=f"Unknown export format: {fmt}")

        state = get_state()
        _refuse_without_an_open_dataset(state)

        # Gate on the same predicate that decides which buttons are rendered.
        # Without this a hand-typed format runs an exporter against a profile it
        # was never meant for and returns a successful download of header-only
        # files (e.g. a darwin-core dataset exported as MetaboLights ISA-Tab).
        offered = adapters.actions_for_profile(
            state.profile, kind="export", enabled=adapter_switch(request)
        )
        if action not in offered:
            raise HTTPException(
                status_code=404,
                detail=f"{fmt} export is not available for the {state.profile} profile.",
            )

        client = state.get_or_create_client()

        from metaseed.adapters import EmptyExportError, run_export

        try:
            files = run_export(
                action,
                client,
                catalog_metadata=state.catalog_metadata,
                identifier=state.dataset_name,
            )
        except ModuleNotFoundError as exc:  # extra not installed
            raise HTTPException(
                status_code=400,
                detail=f"{fmt} export requires the matching metaseed extra.",
            ) from exc
        except (ImportError, AttributeError) as exc:
            # A broken transitive import or a stale ref: a plugin defect must
            # degrade to an error message, not an unhandled 500.
            raise HTTPException(
                status_code=500, detail=f"{fmt} export is misconfigured."
            ) from exc
        except EmptyExportError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:  # any plugin failure degrades to an error page
            raise HTTPException(
                status_code=500, detail=f"{fmt} export failed: {exc}"
            ) from exc

        stem = client.export_filename("xlsx").rsplit(".", 1)[0]
        if len(files) == 1:
            # One file downloads as itself: a zip of one made the person
            # unpack it for nothing (#480).
            ((name, content),) = files.items()
            name = PurePosixPath(name).name
            return StreamingResponse(
                BytesIO(content if isinstance(content, bytes) else content.encode()),
                media_type=_media_type(name),
                headers=attachment_headers(f"{stem}-{name}"),
            )

        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        buffer.seek(0)

        return StreamingResponse(
            buffer,
            media_type="application/zip",
            headers=attachment_headers(f"{stem}-{fmt}.zip"),
        )


def register_import_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register data import routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance for rendering notifications.
        get_state: Callable returning AppState.
    """

    @app.post("/import")
    async def import_file(request: Request, file: UploadFile) -> HTMLResponse:
        """Save an uploaded dataset file as a new dataset, and open it.

        The dataset list's Import. A workbook is refused: it does not record its
        profile, and no dataset is open here to read it with.
        """
        state = get_state()
        raw = await file.read()
        try:
            if raw[:2] == b"PK":
                raise ValueError(  # noqa: TRY301 - reported like every other refused file
                    "A workbook does not record its profile. Open a dataset of "
                    "its profile and choose Import in the dataset's toolbar."
                )
            name, info = import_file_as_new_dataset(
                resolve_dataset_manager(app, state),
                file.filename or "",
                read_dataset_file(raw),
            )
        except ValueError as exc:
            return _import_notification(
                request, templates, "error", f"Import failed: {exc}"
            )
        response = _imported(request, templates, f"Imported as dataset {name}", info)
        response.headers["HX-Redirect"] = f"{app.state.base_url}/dataset/{name}/edit"
        return response

    @app.post("/dataset/{name}/import")
    async def import_file_into(
        request: Request, name: str, file: UploadFile
    ) -> HTMLResponse:
        """Replace the open dataset's records with an uploaded file's, and save it.

        The toolbar's Import, for a dataset file (JSON) or an exported workbook,
        sniffed by content, not filename: an ``.xlsx`` is a zip and starts with
        ``PK``, which no JSON document can.
        """
        state = get_state()
        open_dataset = state.dataset_name
        if open_dataset is None or open_dataset != name:
            # A page left open on another dataset would write into this one.
            raise HTTPException(
                status_code=409,
                detail="That is not the open dataset; reload the page.",
            )
        raw = await file.read()
        try:
            if raw[:2] == b"PK":
                from metaseed.workbook.reader import workbook_to_payload

                client = state.get_or_create_client()
                payload = workbook_to_payload(
                    raw,
                    profile=state.profile,
                    version=state.version or client.version,
                    client=client,
                )
            else:
                payload = read_dataset_file(raw)
            # The session's own name from here on: the one in the URL was only compared.
            info = import_file_into_dataset(
                resolve_dataset_manager(app, state), open_dataset, payload
            )
        except ValueError as exc:
            return _import_notification(
                request, templates, "error", f"Import failed: {exc}"
            )
        response = _imported(
            request,
            templates,
            f"Imported {count_of(info['entity_count'], 'entity', 'entities')} into {open_dataset}",
            info,
        )
        # The records live outside the swapped fragment, so the page reloads.
        response.headers["HX-Trigger"] = "refreshPage"
        return response

    @app.post("/import/source")
    async def import_source(
        request: Request, key: str = Form(...), value: str = Form(...)
    ) -> HTMLResponse:
        """Import a public record from a source database by accession or URL."""
        state = get_state()

        action = adapters.find_action(key)
        if action is None:
            raise HTTPException(status_code=404, detail=f"Unknown importer: {key}")

        # Gate on the same predicate that renders the control. Ungated, a
        # hand-posted key would import a PRIDE project into a darwin-core
        # dataset and replace it with a foreign profile.
        offered = adapters.actions_for_profile(
            state.profile,
            kind="import",
            surface="import-menu",
            enabled=adapter_switch(request),
        )
        if action not in offered:
            raise HTTPException(
                status_code=404,
                detail=f"{key} is not available for the {state.profile} profile.",
            )

        # The import replaces the whole dataset. The page offers it only while
        # the dataset is empty; refused here too, or a hand-posted request
        # would discard what was entered.
        if state.nodes_by_id:
            raise HTTPException(
                status_code=409,
                detail="This dataset already has entities; an import would replace them.",
            )

        try:
            # The importer makes blocking HTTP calls; on the loop, one slow
            # repository stalled every other request.
            info = await run_in_threadpool(
                import_from_source,
                state,
                state.profile,
                value.strip(),
                adapter_switch(request),
            )
        except adapters.ImportSourceError as exc:
            return _import_notification(request, templates, "error", str(exc))
        except ModuleNotFoundError:
            return _import_notification(
                request,
                templates,
                "error",
                f"{action.label} needs the matching metaseed extra installed.",
            )
        except Exception as exc:  # any adapter failure degrades to a message
            return _import_notification(
                request, templates, "error", f"Import failed: {exc}"
            )

        response = _import_notification(
            request,
            templates,
            "success",
            (
                f"Imported {count_of(info['entity_count'], 'entity', 'entities')} "
                f"from {value.strip()} into profile '{info['profile']}'"
            ),
        )
        # The imported entities live outside the swapped fragment, so the page
        # has to reload; a notification alone would leave the user looking at
        # the empty dataset they just filled.
        response.headers["HX-Trigger"] = "refreshPage"
        return response


def _new_dataset_import_route(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register the New Dataset screen's repository import.

    Two requests: the list of identifiers, answered with one pending row each
    and a progress bar; and one request per row, which imports that record.
    The rows ask in turn, so the page shows each outcome as it arrives and how
    far the list has got.
    """

    def _option(request: Request, key: str) -> dict[str, str]:
        options = import_options(adapter_switch(request))
        option = next((o for o in options if o["key"] == key), None)
        if option is None:
            raise HTTPException(status_code=404, detail=f"Unknown importer: {key}")
        return option

    @app.post("/import/new", response_class=HTMLResponse)
    async def import_new(
        request: Request, key: str = Form(...), values: str = Form("")
    ) -> HTMLResponse:
        """One pending row per identifier; each row then asks for its import."""
        _option(request, key)
        identifiers = list(
            dict.fromkeys(line.strip() for line in values.splitlines() if line.strip())
        )
        problem = ""
        if not identifiers:
            problem = "Enter at least one identifier."
        elif len(identifiers) > MAX_IMPORTED_AT_ONCE:
            problem = (
                f"{len(identifiers)} identifiers were entered and one submission "
                f"takes {MAX_IMPORTED_AT_ONCE}. Nothing was imported; split the list."
            )
        return templates.TemplateResponse(
            request,
            "partials/import_results.html",
            {"problem": problem, "key": key, "identifiers": identifiers},
        )

    @app.post("/import/new/record", response_class=HTMLResponse)
    async def import_new_record(
        request: Request, key: str = Form(...), value: str = Form(...)
    ) -> HTMLResponse:
        """Import one identifier as a saved dataset named by its record."""
        option = _option(request, key)
        try:
            # Off the event loop: the importer is blocking HTTP against a
            # repository, and on the loop one slow import stalled every page.
            outcome = await run_in_threadpool(
                import_as_new_dataset,
                resolve_dataset_manager(app, get_state()),
                option["profile"],
                value.strip(),
                adapter_switch(request),
            )
        except adapters.NoImporterError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        response = templates.TemplateResponse(
            request, "partials/import_row.html", {"outcome": outcome}
        )
        # After the swap, so the page counts the finished row it just received.
        response.headers["HX-Trigger-After-Swap"] = json.dumps(
            {
                "importRecordDone": {
                    "status": outcome["status"],
                    "name": outcome.get("name", ""),
                }
            }
        )
        return response


def _import_notification(
    request: Request,
    templates: Jinja2Templates,
    kind: str,
    message: str,
) -> HTMLResponse:
    """Render the shared notification partial for an import outcome."""
    response: HTMLResponse = templates.TemplateResponse(
        request,
        "components/notification.html",
        {"type": kind, "message": message},
    )
    return response


def _imported(
    request: Request, templates: Jinja2Templates, message: str, info: dict[str, Any]
) -> HTMLResponse:
    """What an import that saved its records answers.

    The message, each parent link the import replaced (#879), and each
    reference that names no record of the dataset. Those make it a warning:
    the records are saved, and a reference to look into stays on the page
    until it is closed, where a success fades.
    """
    unresolved = info.get("unresolved") or []
    parts = [message, *info.get("relinked", [])]
    if unresolved:
        parts.append(
            f"{count_of(len(unresolved), 'reference names', 'references name')} "
            "no record: " + "; ".join(unresolved)
        )
    return _import_notification(
        request, templates, "warning" if unresolved else "success", ". ".join(parts)
    )
