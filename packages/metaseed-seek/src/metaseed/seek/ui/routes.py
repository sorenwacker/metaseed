"""Routes for the SEEK adapter — export, provision a model, and sync data.

Gated by the plugin feature switch: every handler 404s unless the ``seek`` adapter
is enabled on the Plugins page. Three capabilities:

- **export** (``/seek/isa-rdf``) — download FAIR Data Station RDF for SEEK's own
  import, and (``/seek/model-ttl``) a model-only TTL for the admin Extended
  Metadata flow;
- **provision** (``POST /seek/provision``) — create Controlled Vocabularies +
  Sample Types in SEEK from the active profile (Phase 1);
- **sync** (``POST /seek/sync``) — push the loaded dataset as Investigations,
  Studies, Assays and Samples (Phase 2).

The provision/sync handlers talk to SEEK over its JSON:API using the URL + API
key configured on the Plugins page.
"""

from __future__ import annotations

import functools
import html
import json
import re
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Form, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from metaseed.seek.connection import check_connection
from metaseed.ui.state import AppState


def _safe_filename(name: str) -> str:
    """ASCII-slug a dataset name for a Content-Disposition filename (no injection)."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-")
    return slug or "dataset"


@dataclass
class SeekSyncJob:
    """A SEEK push running in a background thread, as the page sees it."""

    placed: int = 0
    total: int = 0
    done: bool = False
    result: Any | None = None
    error: str | None = None

    def report(self, placed: int, total: int) -> None:
        self.placed, self.total = placed, total

    @property
    def percent(self) -> int:
        return int(100 * self.placed / self.total) if self.total else 0


def register_seek_routes(  # noqa: C901 - a registrar: its count is the sum of the handlers it defines
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
    base_url: str = "",
) -> None:
    """Register the SEEK export/provision/sync routes."""

    def _enabled(request: Request) -> bool:
        enabled: bool = request.app.state.settings.adapter_enabled("seek")
        return enabled

    def _facade_client(state: AppState) -> Any:
        """Wrap the UI's populated facade in a MetaseedClient (no spec reload).

        Through the public constructor that exists for exactly this — the
        ``__new__`` + private-field version predated it and bypassed whatever
        else ``from_facade`` initializes.
        """
        from metaseed.api.client import MetaseedClient

        return MetaseedClient.from_facade(state.get_or_create_facade())

    def _seek_client(request: Request) -> tuple[Any, str | None]:
        """Build a SEEK API client from settings; return ``(client, error)``."""
        config = request.app.state.settings.get_adapter_config("seek")
        try:
            from metaseed.seek import client_from_settings
        except ModuleNotFoundError:
            return None, "SEEK API access needs httpx: pip install 'metaseed[seek]'."
        try:
            return client_from_settings(config), None
        except ValueError as exc:
            return None, str(exc)

    def _load_profile(state: AppState) -> Any:
        from metaseed.specs.loader import SpecLoader

        facade = state.get_or_create_facade()
        return facade.profile_spec or SpecLoader().load_profile(
            facade.version, facade.profile
        )

    def _load_profile_named(name: str, version: str = "") -> Any:
        """Load a profile by name and version.

        A blank name is the active dataset's profile. A blank version is the
        latest available, preserving the previous behaviour for callers that do
        not care; a given version is loaded as asked, so a profile with several
        versions can be provisioned at the one a dataset was built on rather than
        only its newest.

        Raises:
            ValueError: The one error the routes handle, for a name or version
                this server does not have; a version the loader cannot find
                escaped as a 500 before (#823).
        """
        from metaseed.profiles import ProfileFactory
        from metaseed.specs.loader import SpecLoader, SpecLoadError

        name = (name or "").strip()
        if not name:
            return _load_profile(get_state())
        resolved = (version or "").strip() or ProfileFactory().get_latest_version(name)
        if resolved is None:
            raise ValueError(f"Unknown profile: {name}")
        try:
            return SpecLoader(profile=name).load_profile(resolved, name)
        except SpecLoadError as exc:
            raise ValueError(f"Unknown profile: {name} {resolved}") from exc

    def _model_preview(name: str, version: str = "") -> Any:
        """The browsable Sample-Type/Extended-Metadata projection, or None.

        Degrades to None (the panel simply hides) if the profile cannot be
        loaded or projected, so a preview failure never breaks the page.
        """
        try:
            from metaseed.seek.preview import build_model_preview

            return build_model_preview(_load_profile_named(name, version))
        except Exception:
            return None

    def _stored_project_id(request: Request) -> str:
        """The project chosen on the Plugins page, or ``""`` if none."""
        config = request.app.state.settings.get_adapter_config("seek")
        return str(config.get("project_id", ""))

    def _context(request: Request, **extra: Any) -> dict[str, Any]:
        """Shared template context: export preview + SEEK config + projects."""
        state = get_state()
        facade = state.get_or_create_facade()
        settings = request.app.state.settings
        seek_config = settings.get_adapter_config("seek")

        try:
            from metaseed.seek.fairds import exportable_entity_types

            client = _facade_client(state)
            exported: frozenset[str] | None = exportable_entity_types(client)
        except Exception:
            exported = None

        counts = Counter(node.entity_type for node in state.nodes_by_id.values())
        emit_counts = sorted(
            (etype, n)
            for etype, n in counts.items()
            if exported is None or etype in exported
        )

        # The same probe the Plugins page runs: its short timeout keeps a
        # misconfigured instance from stalling the page, and its message says
        # why the project list is empty instead of a generic "check the URL".
        check = check_connection(seek_config)

        from metaseed.profiles import ProfileFactory
        from metaseed.ui.datasets import get_current_dataset_name

        factory = ProfileFactory()
        profiles = factory.list_profiles()
        profile_versions = {p: factory.list_versions(p) for p in profiles}

        context: dict[str, Any] = {
            "base_url": base_url,
            # The profile the page is about: what the user chose for the last
            # action, else the loaded dataset's. Falling back to the dataset's
            # profile after every action sent a user who provisioned one profile
            # a page, and a model download, for another.
            # A push still running shows its progress on a fresh page load too.
            "sync_job": extra.get("sync_job")
            or (
                state.seek_sync
                if state.seek_sync is not None and not state.seek_sync.done
                else None
            ),
            "profile": extra.get("profile") or facade.profile,
            "version": extra.get("version") or facade.version,
            "profiles": profiles,
            "profile_versions": profile_versions,
            "preview": _model_preview(
                extra.get("profile") or facade.profile,
                extra.get("version") or facade.version,
            ),
            "dataset_name": get_current_dataset_name(state),
            "entity_count": len(state.nodes_by_id),
            "exportable_count": sum(n for _, n in emit_counts),
            "entity_counts": emit_counts,
            "seek_url": seek_config.get("url", ""),
            "api_key_configured": bool(seek_config.get("api_key")),
            "projects": check.projects,
            "connection_message": None if check.ok else check.message,
            "selected_project_id": seek_config.get("project_id", ""),
            "provision_result": None,
            "sync_result": None,
            "action_error": None,
        }
        context.update(
            {
                k: v
                for k, v in extra.items()
                if k not in ("profile", "version", "sync_job")
            }
        )
        return context

    async def _render(request: Request, **extra: Any) -> HTMLResponse:
        """Build the (blocking) template context off the event loop and render."""
        context = await run_in_threadpool(functools.partial(_context, request, **extra))
        return templates.TemplateResponse(request, "seek/index.html", context)

    @app.get("/seek", response_class=HTMLResponse)
    async def seek_page(request: Request) -> HTMLResponse:
        """Render the SEEK page (export preview + provision/sync panels)."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)
        return await _render(request)

    @app.get("/seek/preview", response_class=HTMLResponse)
    async def seek_preview(
        request: Request, profile: str = "", version: str = ""
    ) -> HTMLResponse:
        """Render just the model-preview panel for a profile/version (HTMX).

        Lets the profile/version dropdowns refresh the browsable Sample Types and
        Extended Metadata without a full page load or any write to SEEK.
        """
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)
        preview = await run_in_threadpool(_model_preview, profile, version)
        return templates.TemplateResponse(
            request,
            "seek/_preview.html",
            {
                "preview": preview,
                "profile": profile,
                "version": version,
                "swap_label": True,
            },
        )

    @app.post("/seek/provision", response_class=HTMLResponse)
    async def seek_provision(
        request: Request,
        project_id: str = Form(""),
        profile: str = Form(""),
        version: str = Form(""),
    ) -> HTMLResponse:
        """Provision Controlled Vocabularies + Sample Types from a chosen profile."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)

        client, error = _seek_client(request)
        if client is None:
            return await _render(
                request, action_error=error, profile=profile, version=version
            )

        def work() -> Any:
            from metaseed.seek.client import target_project_id
            from metaseed.seek.provision import provision_profile

            pid = target_project_id(
                client, requested=project_id, configured=_stored_project_id(request)
            )
            # CV terms carry their ontology IRIs when a configured source can
            # name them, as from the CLI. The preview stays label-only: it
            # must render without a network round trip per term.
            return provision_profile(
                client,
                _load_profile_named(profile, version),
                project_id=pid,
                term_source=request.app.state.term_source,
            )

        chosen = {"profile": profile, "version": version}
        try:
            result = await run_in_threadpool(work)
        except Exception as exc:
            return await _render(
                request, action_error=f"Provisioning failed: {exc}", **chosen
            )
        return await _render(
            request,
            provision_result=result,
            provisioned_profile=profile or None,
            **chosen,
        )

    @app.post("/seek/sync", response_class=HTMLResponse)
    async def seek_sync(request: Request, project_id: str = Form("")) -> HTMLResponse:
        """Start pushing the loaded dataset to SEEK; the page then polls for progress.

        A push takes minutes on a real instance (every node is a request, and
        registering a remote data file makes SEEK fetch it), so it runs in a
        background thread and the response carries a progress bar that polls
        ``/seek/sync/progress`` until the result replaces it.
        """
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)

        state = get_state()
        if not state.entity_tree:
            return await _render(request, action_error="No dataset loaded to sync.")
        client, error = _seek_client(request)
        if client is None:
            return await _render(request, action_error=error)
        if state.seek_sync is not None and not state.seek_sync.done:
            return await _render(request, sync_job=state.seek_sync)

        job = SeekSyncJob()

        def work() -> None:
            from metaseed.seek.client import target_project_id
            from metaseed.seek.provision import resolve_cv_ids
            from metaseed.seek.sync import sync_dataset_to_seek

            try:
                pid = target_project_id(
                    client,
                    requested=project_id,
                    configured=_stored_project_id(request),
                )
                profile = _load_profile(state)
                # Sample Types are created per Assay during the walk (a stream
                # chains them), so only the Controlled Vocabularies come from
                # provisioning.
                job.result = sync_dataset_to_seek(
                    client,
                    _facade_client(state),
                    project_id=pid,
                    cv_ids=resolve_cv_ids(client, profile),
                    on_progress=job.report,
                )
            except Exception as exc:
                job.error = f"Sync failed: {exc}"
            finally:
                job.done = True

        state.seek_sync = job
        threading.Thread(target=work, name="seek-sync", daemon=True).start()
        return await _render(request, sync_job=job)

    @app.get("/seek/sync/progress", response_class=HTMLResponse)
    async def seek_sync_progress(request: Request) -> HTMLResponse:
        """The progress bar while the sync runs, the result once it is done (HTMX)."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)
        job = get_state().seek_sync
        if job is None:
            return HTMLResponse("")
        return templates.TemplateResponse(
            request,
            "seek/_sync_result.html",
            {
                "base_url": base_url,
                "sync_job": job,
                "sync_result": job.result if job.done else None,
                "action_error": job.error if job.done else None,
            },
        )

    @app.get("/seek/isa-rdf")
    async def seek_isa_rdf(request: Request) -> Response:
        """Download the current dataset as SEEK-importable ISA RDF (Turtle)."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)

        state = get_state()
        if not state.entity_tree:
            return HTMLResponse(
                "No dataset loaded — build or load a dataset first.", status_code=400
            )
        from metaseed.ui.datasets import get_current_dataset_name

        try:
            from metaseed.seek.fairds import to_fair_data_station_rdf
        except ModuleNotFoundError:
            return HTMLResponse(
                "SEEK export needs rdflib: pip install 'metaseed[seek]'.",
                status_code=503,
            )
        try:
            turtle = to_fair_data_station_rdf(_facade_client(state))
        except Exception:
            return HTMLResponse("Could not build the SEEK RDF.", status_code=500)

        stem = _safe_filename(get_current_dataset_name(state) or "dataset")
        return Response(
            turtle,
            media_type="text/turtle",
            headers={"Content-Disposition": f'attachment; filename="{stem}-seek.ttl"'},
        )

    @app.get("/seek/isa-templates")
    async def seek_isa_templates(
        request: Request, profile: str = "", version: str = ""
    ) -> Response:
        """Download a profile's ISA Templates (for the admin template upload).

        SEEK's ISA-JSON exporter reads each Sample Type's Template to tell an
        assay data file from an assay material, so a dataset cannot be exported
        until an administrator has installed these through *Add default
        Templates* (*Enable/disable features* in SEEK's server administration).
        """
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)

        from metaseed.seek.template_rules import template_problems, vocabulary_clashes
        from metaseed.seek.templates import to_isa_template_json

        try:
            spec = _load_profile_named(profile, version)
        except ValueError:
            # Do NOT echo the (attacker-controllable) profile value into HTML.
            return HTMLResponse("Unknown profile requested.", status_code=400)
        # A clash installs a column with another column's terms (#521).
        problems = [*template_problems(spec), *vocabulary_clashes(spec)]
        if problems:
            # No file SEEK would reject; the SEEK page lists the problems.
            return HTMLResponse(
                "These ISA Templates break SEEK's rules and are not offered: "
                + "; ".join(html.escape(str(p)) for p in problems),
                status_code=409,
            )
        try:
            document = to_isa_template_json(spec)
        except Exception:
            return HTMLResponse("Could not build the ISA templates.", status_code=500)

        # The version is in the name: two versions' files used to share one
        # name and overwrite each other in a Downloads folder (#531).
        stem = _safe_filename(
            f"{spec.name}-isa-templates_{spec.version.replace('.', '_')}"
        )
        return Response(
            json.dumps(document, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{stem}.json"'},
        )

    @app.get("/seek/isa-templates/check", response_class=HTMLResponse)
    async def seek_isa_templates_check(
        request: Request, profile: str = "", version: str = ""
    ) -> HTMLResponse:
        """List the template columns SEEK would install with other terms (HTMX).

        *Add default Templates* links a column to the vocabulary titled like the
        column whenever the instance holds one, whatever its terms (#521).
        """
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)
        from metaseed.seek.template_rules import (
            instance_vocabulary_mismatches,
            vocabulary_clashes,
        )

        def check() -> tuple[list[Any], list[str], str | None]:
            try:
                spec = _load_profile_named(profile, version)
            except ValueError:
                return [], [], "Unknown profile requested."
            # Columns of one name with other terms share a vocabulary on any
            # SEEK, an empty one included: SEEK creates it from the first.
            clashes = [str(clash) for clash in vocabulary_clashes(spec)]
            client, error = _seek_client(request)
            if error:
                return [], clashes, error
            try:
                return instance_vocabulary_mismatches(spec, client), clashes, None
            except Exception as exc:  # any SEEK or network failure, shown as such
                return [], clashes, f"Could not read SEEK: {exc}"

        mismatches, clashes, error = await run_in_threadpool(check)
        return templates.TemplateResponse(
            request,
            "seek/_template_vocabularies.html",
            {"mismatches": mismatches, "clashes": clashes, "error": error},
        )

    def _type_states(profile: str, version: str, request: Request) -> Any:
        """The profile's Extended Metadata Types and their state on the instance.

        Returns ``(spec, states, fair_data_station_types, error)``; ``error``
        is a message to show instead when the profile is unknown, inconsistent
        or SEEK unreachable. ``fair_data_station_types`` are the flat types
        SEEK built from the profile's model .ttl, which the sync also fills.
        """
        from metaseed.seek.model_export import (
            ModelExportError,
            fair_data_station_types,
            read_instance,
            type_definitions,
            type_states,
        )

        try:
            spec = _load_profile_named(profile, version)
        except ValueError:
            return None, [], [], "Unknown profile requested."
        try:
            definitions = type_definitions(spec)
        except ModelExportError as exc:
            return spec, [], [], str(exc)
        client, error = _seek_client(request)
        if error:
            return spec, [], [], error
        try:
            instance = read_instance(client, definitions)
        except Exception as exc:  # any SEEK or network failure, shown as such
            return spec, [], [], f"Could not read SEEK: {exc}"
        return (
            spec,
            type_states(definitions, instance),
            fair_data_station_types(spec, instance),
            None,
        )

    @app.get("/seek/extended-metadata", response_class=HTMLResponse)
    async def seek_extended_metadata(
        request: Request, profile: str = "", version: str = ""
    ) -> HTMLResponse:
        """List the profile's Extended Metadata Types with their state (HTMX)."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)
        from metaseed.seek.model_export import entities_without_type

        spec, states, fds_types, error = await run_in_threadpool(
            _type_states, profile, version, request
        )
        return templates.TemplateResponse(
            request,
            "seek/_extended_metadata.html",
            {
                "states": states,
                "fds_types": fds_types,
                "error": error,
                "profile": profile,
                "version": version,
                "without_type": entities_without_type(spec) if spec else [],
            },
        )

    @app.get("/seek/extended-metadata/file")
    async def seek_extended_metadata_file(
        request: Request, profile: str = "", version: str = "", title: str = ""
    ) -> Response:
        """Download one Extended Metadata Type file, ids of the connected SEEK."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)
        _spec, states, _fds_types, error = await run_in_threadpool(
            _type_states, profile, version, request
        )
        if error:
            return HTMLResponse(html.escape(error), status_code=409)
        state = next((s for s in states if s.definition.title == title), None)
        if state is None:
            return HTMLResponse("No such Extended Metadata Type.", status_code=404)
        if state.state == "installed":
            return HTMLResponse(
                f"Already installed on this SEEK (id {html.escape(str(state.type_id))}).",
                status_code=409,
            )
        if state.document is None:
            return HTMLResponse(
                "Not ready: needs " + html.escape(", ".join(state.waiting_for)),
                status_code=409,
            )
        return Response(
            json.dumps(state.document, indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": "attachment; "
                f'filename="{_safe_filename(state.definition.filename)}"'
            },
        )

    @app.get("/seek/model-ttl")
    async def seek_model_ttl(
        request: Request, profile: str = "", version: str = ""
    ) -> Response:
        """Download a profile's model-only TTL (for the admin Extended Metadata flow)."""
        if not _enabled(request):
            return HTMLResponse("SEEK plugin is disabled", status_code=404)

        try:
            from metaseed.seek.fairds import to_fair_data_station_model_rdf
        except ModuleNotFoundError:
            return HTMLResponse(
                "SEEK export needs rdflib: pip install 'metaseed[seek]'.",
                status_code=503,
            )
        try:
            spec = _load_profile_named(profile, version)
        except ValueError:
            # Do NOT echo the (attacker-controllable) profile value into HTML.
            return HTMLResponse("Unknown profile requested.", status_code=400)
        try:
            turtle = to_fair_data_station_model_rdf(spec)
        except Exception:
            return HTMLResponse("Could not build the model TTL.", status_code=500)

        stem = _safe_filename(profile or get_state().get_or_create_facade().profile)
        return Response(
            turtle,
            media_type="text/turtle",
            headers={"Content-Disposition": f'attachment; filename="{stem}-model.ttl"'},
        )
