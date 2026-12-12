"""HTTP client for a BrAPI v2 server.

Fetches plant-breeding metadata from any server implementing the
[Breeding API](https://brapi.org) v2. The base URL is configurable (BrAPI is a
standard, not a single endpoint) and an optional bearer token authenticates
against protected servers. Requires ``httpx`` (the ``metaseed[brapi]`` extra).
An ``httpx.Client`` can be injected for hermetic testing.

BrAPI wraps every payload as ``{"metadata": ..., "result": {"data": [...]}}``;
each method returns the ``result.data`` list.
"""

from __future__ import annotations

import time
from http import HTTPStatus
from json import JSONDecodeError
from typing import TYPE_CHECKING, Any

try:
    import httpx
except (
    ModuleNotFoundError
) as exc:  # pragma: no cover - exercised only without the extra
    raise ModuleNotFoundError(
        "BrAPI import requires httpx. Install with: pip install 'metaseed[brapi]'"
    ) from exc

from metaseed._http import request_json

MAX_PAGES = 10_000
"""A safety net against a server that never reports its last page."""

if TYPE_CHECKING:
    from collections.abc import Mapping

USER_AGENT = "metaseed (+https://github.com/sorenwacker/metaseed)"


class BrapiEndpointError(RuntimeError):
    """A URL did not answer as a BrAPI v2 server.

    Raised in place of the raw transport error, because the underlying failures
    name nothing: a base URL missing its ``/brapi/v2`` suffix surfaces as a bare
    ``404``, and a server returning an HTML error page surfaces as
    ``JSONDecodeError: Expecting value: line 1 column 1``. Users reported being
    unable to get any endpoint working, with these as the only diagnostics.
    """


def _not_a_brapi_endpoint(
    base_url: str, url: str, exc: Exception
) -> BrapiEndpointError:
    """Turn a transport failure into a message naming the likely mistake."""
    status = getattr(getattr(exc, "response", None), "status_code", None)

    if isinstance(exc, JSONDecodeError):
        detail = (
            f"{url} did not return JSON. It is probably a web page rather than "
            "a BrAPI endpoint"
        )
    elif status == HTTPStatus.NOT_FOUND:
        detail = f"{url} does not exist (404)"
    elif status in (401, 403):
        detail = (
            f"{url} requires authentication ({status}). Pass a bearer token for "
            "this server"
        )
    else:
        detail = f"{url} failed: {exc}"

    hint = ""
    if not base_url.rstrip("/").endswith("brapi/v2"):
        hint = (
            " The base URL must be the BrAPI v2 root, which usually ends in "
            f"/brapi/v2 - '{base_url}' does not."
        )
    return BrapiEndpointError(f"{detail}.{hint}")


#: A request is tried this many times on a transport error (a dropped
#: connection, a name that did not resolve), with a pause that doubles
#: between tries. A trial is thousands of requests over half an hour; one
#: hiccup must not throw them away.
ATTEMPTS = 3
RETRY_PAUSE_SECONDS = 2.0

#: Records asked for per page. Servers default to ten (FAIDARE among them),
#: which made a study of 1737 observation units 174 requests.
PAGE_SIZE = 1000


class BrapiClient:
    """Minimal client for the BrAPI v2 endpoints metaseed imports."""

    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        """Initialize the client.

        Args:
            base_url: BrAPI v2 base URL (e.g.
                ``https://test-server.brapi.org/brapi/v2``).
            token: Optional bearer token for authenticated servers. When given,
                an ``Authorization: Bearer <token>`` header is sent.
            timeout: Per-request timeout in seconds.
            http_client: Optional pre-configured ``httpx.Client`` (e.g. with a
                mock transport for tests). When omitted, a request is issued
                directly via ``httpx``.
        """
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._client = http_client

    def studies(self) -> list[dict[str, Any]]:
        """Return BrAPI ``studies`` objects."""
        return self._get("studies")

    def trial(self, trial_db_id: str) -> dict[str, Any]:
        """Return one BrAPI ``trial`` object, with the studies it lists.

        Args:
            trial_db_id: The ``trialDbId``, as the server spells it in a URL.
        """
        return self._get_one(f"trials/{trial_db_id}")

    def study(self, study_db_id: str) -> dict[str, Any]:
        """Return one BrAPI ``study`` object.

        Args:
            study_db_id: The ``studyDbId``, as the server spells it in a URL.
        """
        return self._get_one(f"studies/{study_db_id}")

    def observation_units(self, study_db_id: str) -> list[dict[str, Any]]:
        """Return BrAPI ``observationunits`` objects for a study.

        Args:
            study_db_id: The ``studyDbId`` to filter observation units by.
        """
        return self._get("observationunits", {"studyDbId": study_db_id})

    def observations_for_study(self, study_db_id: str) -> list[dict[str, Any]]:
        """Return BrAPI ``observations`` objects of a study, where the server filters.

        Not every server honours ``studyDbId`` on ``/observations``: the
        reference server answers with nothing. An empty answer is the caller's
        cue to ask per observation unit instead.

        Args:
            study_db_id: The ``studyDbId`` to filter by.
        """
        return self._get("observations", {"studyDbId": study_db_id})

    def observations_for_unit(
        self, observation_unit_db_id: str
    ) -> list[dict[str, Any]]:
        """Return BrAPI ``observations`` objects for one observation unit.

        An observation belongs to an observation unit, and filtering by unit is
        honoured where filtering by study is not, so this is the reliable way to
        collect a study's measurements: one request per unit already fetched.

        Args:
            observation_unit_db_id: The ``observationUnitDbId`` to filter by.
        """
        return self._get(
            "observations", {"observationUnitDbId": observation_unit_db_id}
        )

    def germplasm(self, study_db_id: str | None = None) -> list[dict[str, Any]]:
        """Return BrAPI ``germplasm`` objects, those of one study when asked.

        Args:
            study_db_id: Restrict to the germplasm of this study. A server
                holding thousands of accessions is not read whole for one
                trial.
        """
        return self._get(
            "germplasm", {"studyDbId": study_db_id} if study_db_id else None
        )

    def variables(self, study_db_id: str) -> list[dict[str, Any]]:
        """Return the BrAPI ``variables`` one study uses, with trait, method and scale.

        Observations name a variable only; its definition, which MIAPPE needs
        for the method and scale, is here.
        """
        return self._get("variables", {"studyDbId": study_db_id})

    def _get_one(self, path: str) -> dict[str, Any]:
        """Issue one GET for a single record and return its ``result``.

        A single-record endpoint carries the object in ``result`` itself, where
        a list endpoint carries a page in ``result.data``.
        """
        url = f"{self._base_url}/{path}"
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            body = self._request(url, None, headers)
        except (httpx.HTTPStatusError, JSONDecodeError) as exc:
            raise _not_a_brapi_endpoint(self._base_url, url, exc) from exc
        result = body.get("result") if isinstance(body, dict) else None
        return result if isinstance(result, dict) else {}

    def _request(
        self, url: str, params: Mapping[str, str] | None, headers: dict[str, str]
    ) -> Any:
        """One GET, tried again after a transport error; the last error is raised."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return request_json(
                    url,
                    params=params,
                    headers=headers,
                    timeout=self._timeout,
                    http_client=self._client,
                )
            except httpx.TransportError:
                if attempt == ATTEMPTS:
                    raise
                time.sleep(RETRY_PAUSE_SECONDS * 2 ** (attempt - 1))
        raise AssertionError("unreachable")

    def _get(
        self, path: str, params: Mapping[str, str] | None = None
    ) -> list[dict[str, Any]]:
        """Issue GET requests and return all ``result.data`` records.

        BrAPI paginates: each response carries ``metadata.pagination.totalPages``
        and one page of ``result.data``. This follows the pages so a server with
        more records than one page is not silently truncated.

        Args:
            path: Endpoint path appended to the base URL.
            params: Optional query parameters.

        Returns:
            The concatenated ``result.data`` records across all pages.
        """
        url = f"{self._base_url}/{path}"
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"

        collected: list[dict[str, Any]] = []
        page = 0
        while True:
            query = {**(params or {}), "pageSize": str(PAGE_SIZE), "page": str(page)}
            try:
                body = self._request(url, query, headers)
            except (httpx.HTTPStatusError, JSONDecodeError) as exc:
                raise _not_a_brapi_endpoint(self._base_url, url, exc) from exc
            if not isinstance(body, dict):
                break
            data = (body.get("result") or {}).get("data")
            if isinstance(data, list):
                collected.extend(d for d in data if isinstance(d, dict))
            pagination = (body.get("metadata") or {}).get("pagination") or {}
            total_pages = pagination.get("totalPages")
            if not isinstance(total_pages, int) or page + 1 >= total_pages or not data:
                break
            page += 1
            if page >= MAX_PAGES:
                break
        return collected
