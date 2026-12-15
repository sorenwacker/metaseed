"""The Plugins page's connection check for a metaseed-hub."""

from __future__ import annotations

import socket
from http import HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import httpx

from metaseed.availability import service_did_not_answer
from metaseed.connection import PROBE_TIMEOUT, ConnectionCheck
from metaseed.hub.client import HubApiError, HubClient, client_from_settings

if TYPE_CHECKING:
    from collections.abc import Mapping


def describe_failure(exc: Exception, url: str) -> str:
    """One sentence for the user on why the hub could not be reached."""
    host = urlsplit(url).netloc or url
    text = str(exc)
    if isinstance(exc, socket.gaierror) or "Name or service not known" in text:
        return f"Cannot resolve {host}. It needs a hostname or address this machine can see."
    if isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout):
        return (
            f"Nothing answered at {host}. Check the URL and that the hub is reachable."
        )
    if isinstance(exc, httpx.TimeoutException):
        return f"{host} did not answer within {PROBE_TIMEOUT:g} seconds."
    if isinstance(exc, HubApiError):
        detail = (exc.detail or "").strip()
        if exc.status_code in (401, 403):
            # The hub says why: SRAM tokens not enabled there, sign in first,
            # SRAM refused with a status. Telling someone to re-copy a token
            # that was copied correctly sends them the wrong way.
            if detail and detail.lower() not in ("unauthorized", "forbidden", "no"):
                return f"The hub rejected the token: {detail}"
            return "The hub rejected the token. Check it was copied whole and has not been revoked."
        if exc.status_code == HTTPStatus.NOT_FOUND:
            return (
                f"{host} answered, but not as a metaseed-hub. Give the hub's base URL."
            )
        if (
            exc.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            and "not checked" in detail.lower()
        ):
            # The hub is up; it could not ask SRAM about the token. Someone
            # else's downtime must not read as a hub failure or a refusal.
            return f"Not checked: {detail}"
        if service_did_not_answer(exc):
            return f"{host} is not serving the hub right now (HTTP {exc.status_code})."
        return f"The hub answered HTTP {exc.status_code}: {exc.detail}"
    return f"Could not reach the hub at {host}: {exc}"


def _missing_endpoint(client: HubClient, config: Mapping[str, str]) -> str:
    """Why a hub answered 404 for the endpoint the exchange needs.

    Either the URL is not a hub at all, or it is one running a version from
    before the endpoint existed. ``/api/health`` answers on an old hub and a
    new one alike and names the version, which is what tells the two apart.

    Args:
        client: The client that just met the 404.
        config: The stored ``hub`` adapter config, for the host in the message.

    Returns:
        One sentence naming the version, or saying the URL is not a hub.
    """
    host = urlsplit(config.get("url", "")).netloc or config.get("url", "")
    try:
        health = client.health()
    except (HubApiError, httpx.HTTPError, ValueError):
        health = None
    if not isinstance(health, dict):
        return f"{host} answered, but not as a metaseed-hub. Give the hub's base URL."
    version = health.get("version", "an unknown version")
    return (
        f"{host} is a metaseed-hub running {version}, which does not serve the "
        "endpoints this needs. It has to be updated to a release that has them "
        "before datasets or profiles can be pushed to it."
    )


def check_connection(
    config: Mapping[str, str],
    *,
    timeout: float = PROBE_TIMEOUT,
    http_client: httpx.Client | None = None,
) -> ConnectionCheck:
    """Ask the hub who the token is, and report it or the failure.

    Args:
        config: The stored ``hub`` adapter config (``url``, ``token``).
        timeout: Per-request bound; small, since this runs from a settings page.
        http_client: Injected transport, for tests.
    """
    try:
        client = client_from_settings(config, timeout=timeout, http_client=http_client)
    except ValueError as exc:
        return ConnectionCheck(ok=False, message=str(exc))
    try:
        me = client.me()
    except HubApiError as exc:
        if exc.status_code == HTTPStatus.NOT_FOUND:
            # A hub from before this endpoint existed is a real hub running an
            # old version, not a wrong URL -- and telling someone to check a
            # URL that is right sends them the wrong way.
            return ConnectionCheck(ok=False, message=_missing_endpoint(client, config))
        return ConnectionCheck(
            ok=False, message=describe_failure(exc, config.get("url", ""))
        )
    except (httpx.HTTPError, ValueError) as exc:
        # Unreachable, or answered with something that is not JSON: each is a
        # diagnosis. A bug is raised (#620).
        return ConnectionCheck(
            ok=False, message=describe_failure(exc, config.get("url", ""))
        )
    return ConnectionCheck(
        ok=True,
        message=f"Connected as {me.get('email', '?')} in tenant {me.get('tenant_name', '?')}.",
    )
