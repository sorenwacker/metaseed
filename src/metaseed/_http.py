"""Shared HTTP helper for the repository importer clients.

Issues a GET and returns parsed JSON, retrying transient failures — connection
and timeout errors, and ``429``/``5xx`` responses — with exponential backoff.
Used by the ENA / BrAPI / PRIDE / MetaboLights clients, each of which already
requires ``httpx`` (its respective ``metaseed[...]`` extra), so importing this
module behind those clients is safe.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

import httpx

from metaseed.availability import status_did_not_answer

if TYPE_CHECKING:
    from collections.abc import Mapping


def pause(seconds: float) -> None:
    """Wait between two tries; the one place a retry waits, so tests can skip it.

    Callers outside this module call it as ``_http.pause`` so that the unit-test
    fixture replacing it reaches them too.
    """
    time.sleep(seconds)


def request_json(
    url: str,
    *,
    params: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 30.0,
    retries: int = 3,
    backoff: float = 0.5,
    http_client: httpx.Client | None = None,
) -> Any:
    """GET ``url`` and return parsed JSON, retrying transient failures.

    Args:
        url: The URL to request.
        params: Optional query parameters.
        headers: Optional request headers.
        timeout: Per-request timeout in seconds (ignored when ``http_client`` is
            provided, which carries its own configuration).
        retries: Maximum number of retries after the first attempt.
        backoff: Base backoff in seconds; attempt ``n`` waits
            ``backoff * 2**n`` before retrying.
        http_client: Optional pre-configured ``httpx.Client`` (e.g. a mock
            transport for tests).

    Returns:
        The decoded JSON body.

    Raises:
        httpx.HTTPStatusError: On a non-retryable error response, or once
            retries on a retryable status are exhausted.
        httpx.TransportError: On a connection/timeout failure once retries are
            exhausted.
    """
    return _get(
        url,
        params=params,
        headers=headers,
        timeout=timeout,
        retries=retries,
        backoff=backoff,
        http_client=http_client,
    ).json()


def request_text(
    url: str,
    *,
    headers: Mapping[str, str] | None = None,
    timeout: float = 30.0,
    retries: int = 3,
    backoff: float = 0.5,
    http_client: httpx.Client | None = None,
) -> str:
    """GET ``url`` and return the body as text, retrying transient failures.

    Redirects are followed: a download server may answer a directory or a
    file with one.

    Args:
        url: The URL to request.
        headers: Optional request headers.
        timeout: Per-request timeout in seconds (ignored when ``http_client`` is
            provided, which carries its own configuration).
        retries: Maximum number of retries after the first attempt.
        backoff: Base backoff in seconds; attempt ``n`` waits
            ``backoff * 2**n`` before retrying.
        http_client: Optional pre-configured ``httpx.Client`` (e.g. a mock
            transport for tests).

    Returns:
        The response body.

    Raises:
        httpx.HTTPStatusError: On a non-retryable error response, or once
            retries on a retryable status are exhausted.
        httpx.TransportError: On a connection/timeout failure once retries are
            exhausted.
    """
    return _get(
        url,
        headers=headers,
        timeout=timeout,
        retries=retries,
        backoff=backoff,
        http_client=http_client,
        follow_redirects=True,
    ).text


def _get(
    url: str,
    *,
    params: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float,
    retries: int,
    backoff: float,
    http_client: httpx.Client | None,
    follow_redirects: bool = False,
) -> httpx.Response:
    """The one retry loop: GET ``url`` until it answers or the retries run out.

    Args:
        url: The URL to request.
        params: Optional query parameters.
        headers: Optional request headers.
        timeout: Per-request timeout in seconds, without ``http_client``.
        retries: Maximum number of retries after the first attempt.
        backoff: Base backoff in seconds, doubled per retry.
        http_client: Optional pre-configured ``httpx.Client``.
        follow_redirects: Follow a redirect answer. When False, a given
            ``http_client`` keeps its own setting.

    Returns:
        The successful response.

    Raises:
        httpx.HTTPStatusError: On a non-retryable error response, or once
            retries on a retryable status are exhausted.
        httpx.TransportError: On a connection/timeout failure once retries are
            exhausted.
    """
    attempt = 0
    while True:
        try:
            if http_client is not None:
                response = http_client.get(
                    url,
                    params=params,
                    headers=headers,
                    follow_redirects=follow_redirects or httpx.USE_CLIENT_DEFAULT,
                )
            else:
                response = httpx.get(
                    url,
                    params=params,
                    headers=headers,
                    timeout=timeout,
                    follow_redirects=follow_redirects,
                )
        except httpx.TransportError:  # TimeoutException is a TransportError subclass
            if attempt >= retries:
                raise
            pause(backoff * 2**attempt)
            attempt += 1
            continue

        if status_did_not_answer(response.status_code) and attempt < retries:
            pause(backoff * 2**attempt)
            attempt += 1
            continue

        response.raise_for_status()
        return response
