"""Check a stored SEEK configuration against the live instance.

Two read-only requests: ``GET /projects`` asks whether the URL is a reachable
SEEK API and which projects are visible, and ``GET /people/current`` whose
account the key is, since SEEK answers a key it does not know as no key and
lists its public projects all the same (#653). :func:`describe_failure` turns the ways that request fails
into sentences that name the cause — a hostname that does not resolve, a port
nothing answers on, a rejected key, a downed instance, and a URL that is not
an API root each have a different fix, so each gets its own message rather
than a shared "check the URL and the key".
"""

from __future__ import annotations

import socket
from http import HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import httpx

from metaseed.availability import service_did_not_answer
from metaseed.connection import PROBE_TIMEOUT, ConnectionCheck
from metaseed.seek.client import client_from_settings
from metaseed.seek.errors import SeekApiError

if TYPE_CHECKING:
    from collections.abc import Mapping


def describe_failure(exc: Exception, url: str) -> str:
    """Name the cause of a failed SEEK request at ``url``."""
    host = urlsplit(url).netloc or url
    text = str(exc)
    if (
        isinstance(exc, socket.gaierror)
        or "nodename nor servname" in text
        or "name resolution" in text
        or "Name or service not known" in text
    ):
        return f"Cannot resolve {host}. It needs a hostname or address this machine can see."
    if isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout):
        return (
            f"Nothing answered at {host}. Check the port and that the instance "
            "is running and reachable from this machine."
        )
    if isinstance(exc, httpx.TimeoutException):
        return f"{host} did not answer within {PROBE_TIMEOUT:g} seconds."
    code = (
        exc.status_code
        if isinstance(exc, SeekApiError)
        else exc.response.status_code
        if isinstance(exc, httpx.HTTPStatusError)
        else None
    )
    if code is not None:
        if code in (401, 403):
            return "SEEK rejected the API key. Check it was copied whole and has not expired."
        if service_did_not_answer(exc):
            return (
                f"{host} is not serving SEEK right now (HTTP {code}). The instance "
                "or the proxy in front of it is down; try again once it is back."
            )
        if code == HTTPStatus.NOT_FOUND:
            return (
                f"{host} answered, but not as a SEEK API. Give the instance's base "
                "URL, without /api or a path."
            )
        return f"SEEK answered HTTP {code} for {host}."
    return f"Could not reach SEEK at {host}: {exc}"


def check_connection(
    config: Mapping[str, str],
    *,
    timeout: float = PROBE_TIMEOUT,
    http_client: httpx.Client | None = None,
) -> ConnectionCheck:
    """Ask the configured SEEK for its projects and report what happened.

    Args:
        config: The stored ``seek`` adapter config (``url``, ``api_key``).
        timeout: Per-request bound; small, since this runs from a settings page.
        http_client: Injected transport, for tests.
    """
    try:
        client = client_from_settings(config, timeout=timeout, http_client=http_client)
    except ValueError as exc:
        return ConnectionCheck(ok=False, message=str(exc))
    try:
        projects = client.list_projects()
    except (SeekApiError, httpx.HTTPError, ValueError) as exc:
        # Refused, unreachable, or answered with something that is not JSON:
        # each is a diagnosis. A bug is raised (#620).
        return ConnectionCheck(
            ok=False, message=describe_failure(exc, config.get("url", ""))
        )
    noun = "project" if len(projects) == 1 else "projects"
    if not (config.get("api_key") or "").strip():
        return ConnectionCheck(
            ok=True,
            message=(
                f"Connected without an API key: {len(projects)} public {noun} "
                "visible. Provision and Sync need a key."
            ),
            projects=projects,
        )
    try:
        account = client.current_person()
    except (SeekApiError, httpx.HTTPError, ValueError) as exc:
        return ConnectionCheck(
            ok=False, message=describe_failure(exc, config.get("url", ""))
        )
    if account is None:
        # SEEK answers an unknown key as no key: the projects above are only
        # the public ones (#653).
        return ConnectionCheck(
            ok=False,
            message=(
                "SEEK did not recognise the API key: it answers an unknown key as "
                "no key at all. Copy the key again, or create a new one in SEEK."
            ),
        )
    return ConnectionCheck(
        ok=True,
        message=f"Connected as {account}: {len(projects)} {noun} visible.",
        projects=projects,
    )
