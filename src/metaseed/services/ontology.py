"""Centralized ontology lookup service with caching and rate limiting.

This module provides an `OntologyService` class that manages OLS4 API requests
with caching and rate limiting to reduce load on the external API.

One instance serves the process (`get_ontology_service`), so the cache and
rate limiter cover every request it makes (#697).

Configuration via environment variables:
- METASEED_OLS_CACHE_TTL: Cache TTL in seconds (default: 600)
- METASEED_OLS_RATE_LIMIT: Max requests per minute (default: 60)
- METASEED_OLS_BASE_URL: OLS4 API base URL (default: https://www.ebi.ac.uk/ols4/api)

Example:
    >>> from metaseed.services import get_ontology_service
    >>> service = get_ontology_service()
    >>> results = service.search_sync("drought", ontology="pato")
    >>> term = service.get_term_sync("PATO:0000001")

    This adapter is synchronous; async access goes through
    :class:`~metaseed.services.terms.TermRouter`, whose ``search``/``get_term``
    wrap the sync implementations in a worker thread. The async twins that
    lived here were byte-for-byte copies that had already drifted once.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any, Self, cast
from urllib.parse import quote

import httpx

from metaseed.availability import service_did_not_answer, status_did_not_answer
from metaseed.services.term_check import (
    Materialisation,
    SourceCapabilities,
    TermSourceUnavailableError,
    obo_iri,
    ontology_of,
)

logger = logging.getLogger(__name__)

try:
    from metaseed._version import __version__ as _metaseed_version
except ImportError:  # pragma: no cover - version file is generated at build time
    _metaseed_version = "0.0.0+unknown"

# Default configuration
DEFAULT_CACHE_TTL = 600  # 10 minutes
DEFAULT_RATE_LIMIT = 60  # requests per minute
DEFAULT_BASE_URL = "https://www.ebi.ac.uk/ols4/api"
DEFAULT_TIMEOUT = 30.0

# How many ancestors to ask for in one page. Deep OBO hierarchies run to a few
# dozen; a page that does not cover them is reported as "could not say" rather
# than as "not an ancestor".
_ANCESTOR_PAGE_SIZE = 500

# Identify the client to EMBL-EBI. EMBL-EBI's fair-use terms ask that traffic not
# degrade service for others; sending a descriptive User-Agent lets them contact
# us about load rather than block an anonymous client.
USER_AGENT = f"metaseed/{_metaseed_version} (+https://github.com/sorenwacker/metaseed)"
DEFAULT_HEADERS = {"User-Agent": USER_AGENT}

#: Seconds the service stops asking after a request got no answer (#773): a
#: lookup in that window raises at once, without a request and without a place
#: in the rate limit, and the caller reports it as not checked.
OUTAGE_SECONDS = 60


class _MissingSentinel:
    """Sentinel type marking a cache miss, distinct from a cached ``None``."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "<MISSING>"


# Sentinel distinguishing "key absent/expired" from a cached negative result.
_MISSING = _MissingSentinel()


_IDENTIFIER = re.compile(
    r"(?:(?:https?://purl\.obolibrary\.org/obo/)?[A-Za-z][A-Za-z0-9]*[:_])?(\d+)"
)


def _identifier_query(text: str) -> str:
    """The identifier as OLS's identifier fields match it: ``PREFIX:number``."""
    match = re.fullmatch(
        r"(?:https?://purl\.obolibrary\.org/obo/)?([A-Za-z][A-Za-z0-9]*)[:_](\d+)",
        text.strip(),
    )
    return f"{match.group(1)}:{match.group(2)}" if match else text.strip()


def _identifier_number(text: str) -> str | None:
    """The number of an identifier: ``3702``, ``NCBITaxon:3702``, its IRI; else None."""
    match = _IDENTIFIER.fullmatch(str(text).strip())
    return match.group(1).lstrip("0") or "0" if match else None


class OntologyServiceError(TermSourceUnavailableError):
    """Raised when an OLS4 term lookup fails for a non-404 (transport/server) reason.

    This is distinct from a genuine 404 (term absent). It lets callers honor a
    fail-open contract: treat unreachable-service errors as inconclusive rather
    than as proof a term does not exist. A :class:`TermSourceUnavailableError`,
    the type every other OLS request raises for an outage, so one ``except``
    catches them all (#835).
    """


@dataclass
class CacheEntry:
    """A cached value with expiration timestamp."""

    value: Any
    expires_at: float

    def is_expired(self: Self) -> bool:
        """Check if this cache entry has expired."""
        return time.time() >= self.expires_at


@dataclass
class OntologySearchResult:
    """Result from an ontology term search."""

    term_id: str
    label: str
    description: str | None = None
    ontology: str | None = None
    iri: str | None = None
    short_form: str | None = None

    def to_dict(self: Self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "term_id": self.term_id,
            "label": self.label,
            "description": self.description,
            "ontology": self.ontology,
            "iri": self.iri,
            "short_form": self.short_form,
        }


@dataclass
class OntologyTerm:
    """Detailed information about an ontology term.

    Carries everything a caller reports about a term, obsolescence and the OBO
    namespace included, so no caller asks OLS a second time for the parts this
    one left out (#700).
    """

    term_id: str
    label: str
    description: str | None = None
    ontology: str | None = None
    iri: str | None = None
    synonyms: list[str] = field(default_factory=list)
    is_obsolete: bool = False
    namespace: Any = None

    def to_dict(self: Self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "term_id": self.term_id,
            "label": self.label,
            "description": self.description,
            "ontology": self.ontology,
            "iri": self.iri,
            "synonyms": self.synonyms,
            "is_obsolete": self.is_obsolete,
            "namespace": self.namespace,
        }


class RateLimiter:
    """Sliding window rate limiter.

    Tracks request timestamps and blocks when the rate limit is exceeded. One
    limiter serves every thread of the process, so the check and the record of
    a request are made under a lock: two threads could otherwise both see room
    for one more request and both send it.
    """

    def __init__(self, max_requests: int, window_seconds: int = 60) -> None:
        """Initialize the rate limiter.

        Args:
            max_requests: Maximum requests allowed in the window.
            window_seconds: Time window in seconds (default: 60).
        """
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._request_times: list[float] = []
        self._lock = threading.Lock()

    def acquire_sync(self: Self) -> None:
        """Wait until a request is allowed, then record it."""
        with self._lock:
            self._acquire_locked()

    def _acquire_locked(self: Self) -> None:
        now = time.time()
        cutoff = now - self._window_seconds

        # Remove expired timestamps
        self._request_times = [t for t in self._request_times if t > cutoff]

        if len(self._request_times) >= self._max_requests:
            # Wait until oldest request expires
            oldest = self._request_times[0]
            wait_time = oldest + self._window_seconds - now
            if wait_time > 0:
                logger.debug("Rate limit reached, waiting %.2f seconds", wait_time)
                time.sleep(wait_time)
                # Clean up again after waiting
                now = time.time()
                cutoff = now - self._window_seconds
                self._request_times = [t for t in self._request_times if t > cutoff]

        self._request_times.append(time.time())


class OntologyService:
    """Centralized ontology lookup service with caching and rate limiting.

    Provides methods for searching and retrieving ontology terms from OLS4
    with automatic caching and rate limiting to reduce load on the API.

    The configured instance is obtained via `get_ontology_service()`, one per
    process, so the cache and rate limiter are shared by every request.

    Attributes:
        cache_ttl: Time-to-live for cache entries in seconds.
        rate_limit: Maximum requests per minute.
        base_url: OLS4 API base URL.
    """

    def __init__(
        self,
        cache_ttl: int | None = None,
        rate_limit: int | None = None,
        base_url: str | None = None,
    ) -> None:
        """Initialize the ontology service.

        Args:
            cache_ttl: Cache TTL in seconds (default from env or 600).
            rate_limit: Max requests per minute (default from env or 60).
            base_url: OLS4 API base URL (default from env or standard OLS4).
        """
        self.cache_ttl = cache_ttl or int(
            os.environ.get("METASEED_OLS_CACHE_TTL", DEFAULT_CACHE_TTL)
        )
        self.rate_limit = rate_limit or int(
            os.environ.get("METASEED_OLS_RATE_LIMIT", DEFAULT_RATE_LIMIT)
        )
        self.base_url = base_url or os.environ.get(
            "METASEED_OLS_BASE_URL", DEFAULT_BASE_URL
        )

        self._cache: dict[str, CacheEntry] = {}
        self._rate_limiter = RateLimiter(self.rate_limit)
        # time.monotonic() until which OLS counts as not answering (#773).
        self._down_until = 0.0

        logger.debug(
            "OntologyService initialized: cache_ttl=%d, rate_limit=%d/min",
            self.cache_ttl,
            self.rate_limit,
        )

    def _get_cached(self: Self, key: str) -> Any:
        """Get a value from the cache if not expired.

        Args:
            key: Cache key.

        Returns:
            The cached value (which may legitimately be ``None`` for a cached
            negative result), or the ``_MISSING`` sentinel if the key is absent
            or expired. Callers must compare against ``_MISSING`` rather than
            ``None`` so a cached negative is not mistaken for a cache miss.
        """
        entry = self._cache.get(key)
        if entry is None:
            return _MISSING
        if entry.is_expired():
            # pop, not del: another thread may have dropped it already.
            self._cache.pop(key, None)
            return _MISSING
        return entry.value

    def _set_cached(self: Self, key: str, value: Any) -> None:
        """Store a value in the cache.

        Args:
            key: Cache key.
            value: Value to cache.
        """
        self._cache[key] = CacheEntry(
            value=value,
            expires_at=time.time() + self.cache_ttl,
        )

    def _get(
        self: Self, url: str, params: dict[str, Any] | None = None
    ) -> httpx.Response:
        """One GET to OLS, the only way this service makes a request.

        The outage window, the rate limit and the request live here, so no
        lookup can skip them (#773). After a request that got no answer, as
        :mod:`metaseed.availability` decides it (a transport error, a ``429``
        or a ``5xx``), every call for
        :data:`OUTAGE_SECONDS` raises at once, without a request and without
        taking a place in the rate limit. The outage is logged here, once, as
        the window opens; the lookups refused inside it log nothing (#910).

        Args:
            url: The full request URL.
            params: Query parameters.

        Returns:
            The response, its status not yet checked.

        Raises:
            httpx.RequestError: If OLS is in an outage window or did not answer.
        """
        if time.monotonic() < self._down_until:
            raise httpx.ConnectError(
                f"{self.base_url} did not answer a moment ago; not asked again "
                f"for {OUTAGE_SECONDS} seconds"
            )
        self._rate_limiter.acquire_sync()
        try:
            with httpx.Client(
                timeout=DEFAULT_TIMEOUT, headers=DEFAULT_HEADERS
            ) as client:
                response = client.get(url, params=params)
        except httpx.RequestError as exc:
            if service_did_not_answer(exc):
                self._stop_asking(exc)
            else:
                logger.warning("OLS4 request failed: %s", exc)
            raise
        if status_did_not_answer(response.status_code):
            self._stop_asking(f"HTTP {response.status_code}")
        return response

    def _stop_asking(self: Self, reason: object) -> None:
        """Open the outage window, and say so once."""
        self._down_until = time.monotonic() + OUTAGE_SECONDS
        logger.warning(
            "%s did not answer (%s); ontology terms are not checked for the "
            "next %d seconds",
            self.base_url,
            reason,
            OUTAGE_SECONDS,
        )

    def clear_cache(self: Self) -> None:
        """Clear all cached entries."""
        self._cache.clear()
        logger.debug("Ontology cache cleared")

    def get_cache_stats(self: Self) -> dict[str, int]:
        """Get cache statistics.

        Returns:
            Dictionary with cache stats (size, expired count).
        """
        now = time.time()
        entries = list(self._cache.values())  # a snapshot: other threads write
        total = len(entries)
        expired = sum(1 for e in entries if e.expires_at < now)
        return {
            "total_entries": total,
            "expired_entries": expired,
            "valid_entries": total - expired,
        }

    def search_sync(
        self: Self,
        query: str,
        ontology: str | None = None,
        rows: int = 10,
        exact: bool = False,
        within: str | None = None,
    ) -> list[OntologySearchResult]:
        """Synchronous version of search for non-async contexts.

        Args:
            query: Search query string.
            ontology: Optional ontology ID to filter.
            rows: Maximum number of results.
            exact: If True, only return exact matches.
            within: Restrict to terms beneath this one, e.g. ``JERM:00025``.
                Scoping by whole ontology cannot tell a technology type from a
                file format when both come from the same ontology (#229).

        Returns:
            List of OntologySearchResult objects.

        Raises:
            TermSourceUnavailableError: If OLS does not answer. The caller
                reports "not searched", never "no results".
        """
        if not query or not query.strip():
            return []

        # The branch joins the key only when there is one, so an unscoped
        # search keeps the key it has always had and its cached entries.
        cache_key = f"search:{query}:{ontology}:{rows}:{exact}"
        if within:
            cache_key += f":{within}"

        # Check cache
        cached = self._get_cached(cache_key)
        if cached is not _MISSING:
            logger.debug("Cache hit for search: %s", query)
            # Return a copy so a caller mutating the list cannot corrupt the cache.
            return list(cached)

        params: dict[str, Any] = {
            "q": query,
            "rows": rows,
            "fieldList": "iri,label,short_form,obo_id,ontology_name,ontology_prefix,description",
        }
        if ontology:
            params["ontology"] = ontology.lower()
        if exact:
            params["exact"] = "true"
        if within:
            # OLS restricts to a subtree by the ancestor's IRI, not its CURIE.
            iri = obo_iri(within)
            if iri:
                params["childrenOf"] = iri

        results = self._search_request(params)

        # OLS searches names, so a typed identifier ("3702" in an NCBITaxon
        # field) found terms with that number in their name. Asked by the
        # identifier fields, the term that is exactly it goes first.
        number = _identifier_number(query)
        if number is not None:
            by_id = self._search_request(
                {
                    **params,
                    "q": _identifier_query(query),
                    "queryFields": "obo_id,short_form",
                }
            )
            exact_hits = [r for r in by_id if _identifier_number(r.term_id) == number]
            seen = {r.term_id for r in exact_hits}
            results = exact_hits + [r for r in results if r.term_id not in seen]

        # Cache results
        self._set_cached(cache_key, results)
        logger.debug("Cached search results for: %s (%d results)", query, len(results))

        # Return a copy so a caller mutating the list cannot corrupt the cache.
        return list(results)

    def _search_request(
        self: Self, params: dict[str, Any]
    ) -> list[OntologySearchResult]:
        """One OLS search request, parsed.

        Raises:
            TermSourceUnavailableError: If OLS does not answer.
        """
        try:
            response = self._get(f"{self.base_url}/search", params)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPStatusError, httpx.RequestError) as e:
            # Not ``[]``: an empty list means "nothing matches", and a picker or
            # agent shown that cannot tell it from OLS being down.
            raise TermSourceUnavailableError(
                f"{self.base_url} did not answer the search: {e}"
            ) from e

        results: list[OntologySearchResult] = []
        for doc in data.get("response", {}).get("docs", []):
            term_id = doc.get("obo_id") or doc.get("short_form") or ""
            results.append(
                OntologySearchResult(
                    term_id=term_id,
                    label=doc.get("label", ""),
                    description=(doc.get("description") or [""])[0]
                    if doc.get("description")
                    else None,
                    ontology=doc.get("ontology_prefix") or doc.get("ontology_name"),
                    iri=doc.get("iri"),
                    short_form=doc.get("short_form"),
                )
            )
        return results

    def get_term_sync(self: Self, term_id: str) -> OntologyTerm | None:
        """Synchronous version of get_term.

        Args:
            term_id: Ontology term ID.

        Returns:
            OntologyTerm object, or None if the term genuinely does not exist
            (HTTP 404).

        Raises:
            OntologyServiceError: If the OLS4 service is unreachable or returns
                a non-404 error. This is distinct from a missing term so callers
                can fail open rather than treat an outage as proof of absence.
        """
        if not term_id:
            return None

        cache_key = f"term:{term_id}"

        # Check cache
        cached = self._get_cached(cache_key)
        if cached is not _MISSING:
            logger.debug("Cache hit for term: %s", term_id)
            return cast("OntologyTerm | None", cached)

        # Parse term ID to get ontology
        ontology = ontology_of(term_id)
        if not ontology:
            logger.warning("Could not determine ontology from term ID: %s", term_id)
            return None

        # Construct the OLS4 term path. The endpoint expects the full IRI
        # double-URL-encoded as a single path segment.
        iri = obo_iri(term_id)
        encoded_iri = quote(quote(iri, safe=""), safe="") if iri else ""

        try:
            response = self._get(
                f"{self.base_url}/ontologies/{ontology}/terms/{encoded_iri}"
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == HTTPStatus.NOT_FOUND:
                logger.debug("Term not found: %s", term_id)
                self._set_cached(cache_key, None)
                return None
            if not status_did_not_answer(e.response.status_code):
                logger.warning("OLS4 term lookup error: %s", e)
            raise OntologyServiceError(
                f"OLS4 term lookup failed for '{term_id}': {e}"
            ) from e
        except httpx.RequestError as e:
            # Logged by _get.
            raise OntologyServiceError(
                f"OLS4 term request failed for '{term_id}': {e}"
            ) from e

        # Parse result
        term = OntologyTerm(
            term_id=data.get("obo_id") or data.get("short_form") or term_id,
            label=data.get("label", ""),
            description=(data.get("description") or [""])[0]
            if data.get("description")
            else None,
            ontology=data.get("ontology_prefix") or data.get("ontology_name"),
            iri=data.get("iri"),
            synonyms=data.get("synonyms", []),
            is_obsolete=bool(data.get("is_obsolete", False)),
            namespace=(data.get("annotation") or {}).get("has_obo_namespace"),
        )

        # Cache result
        self._set_cached(cache_key, term)
        logger.debug("Cached term: %s", term_id)

        return term

    def list_ontologies_sync(self: Self, limit: int = 50) -> list[dict[str, Any]]:
        """The ontologies this service holds, newest listing each call.

        Answers "what can I search in?" — the question a person asks before a
        search, and the one the MCP server's ``list_ontologies`` tool answers.
        It lives here because this adapter is the only place allowed to speak
        OLS4, so the CLI and the agent ask the same service the same way.

        Args:
            limit: How many to return, 1..500.

        Returns:
            One dictionary per ontology: ``id``, ``title``, ``prefix``,
            ``description`` and ``homepage``.

        Raises:
            TermSourceUnavailableError: If the service does not answer. The
                caller reports "not checked", never a failure of the data.
        """
        try:
            response = self._get(
                f"{self.base_url}/ontologies", {"size": min(max(1, limit), 500)}
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPStatusError, httpx.RequestError) as exc:
            raise TermSourceUnavailableError(
                f"{self.base_url} did not answer: {exc}"
            ) from exc
        listed = []
        for entry in payload.get("_embedded", {}).get("ontologies", []):
            config = entry.get("config", {})
            listed.append(
                {
                    "id": entry.get("ontologyId"),
                    "title": config.get("title"),
                    "prefix": config.get("preferredPrefix"),
                    "description": config.get("description"),
                    "homepage": config.get("homepage"),
                }
            )
        return listed

    def capabilities(self: Self) -> SourceCapabilities:
        """What OLS4 is, as this adapter sees it.

        Interactive by default because that is what it has always been used
        for here, and a default that disabled typeahead for every existing
        installation would be a worse answer than the problem. A deployment
        that has measured otherwise -- plan07 saw 51 seconds for PO against
        20-55 ms from a local store -- registers its own fast source ahead of
        this one and marks this one non-interactive by wrapping it (#247).

        Nothing is materialised: the terms stay on EBI's servers.
        """
        return SourceCapabilities(
            name="OLS4",
            interactive=True,
            materialisation=Materialisation.NONE,
            note=f"remote service at {self.base_url}",
        )

    def is_within_sync(self: Self, term_id: str, ancestor: str) -> bool | None:
        """Whether ``term_id`` sits beneath ``ancestor`` in its own ontology.

        Asked of OLS4's ``hierarchicalAncestors`` endpoint, which is the same
        relation ``childrenOf`` scopes a search by -- so a picker and the check
        that follows it agree about what the branch contains.

        Args:
            term_id: The term to place, e.g. ``CO_715:0000129``.
            ancestor: The branch root the field declares, e.g. ``CO_715:0000006``.

        Returns:
            ``True`` or ``False`` when OLS answered, and ``None`` when it could
            not be asked at all -- a term or ontology it does not carry, an
            unusable identifier, or a service that did not respond. ``None`` is
            reported as *not checked*; only a real answer may call a value
            wrong.
        """
        if not term_id or not ancestor:
            return None

        ontology = ontology_of(term_id)
        iri = obo_iri(term_id)
        ancestor_iri = obo_iri(ancestor)
        if not ontology or not iri or not ancestor_iri:
            return None

        if term_id.strip().lower() == ancestor.strip().lower():
            # A term is within itself; "within this branch" reads inclusively.
            return True

        cache_key = f"within:{term_id}:{ancestor}"
        cached = self._get_cached(cache_key)
        if cached is not _MISSING:
            return cast("bool | None", cached)

        encoded_iri = quote(quote(iri, safe=""), safe="")
        url = (
            f"{self.base_url}/ontologies/{ontology}/terms/{encoded_iri}"
            f"/hierarchicalAncestors"
        )
        try:
            response = self._get(url, {"size": _ANCESTOR_PAGE_SIZE})
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPStatusError as e:
            # A 404 here means OLS does not carry this term or its ontology --
            # not that the term has no ancestors, which it answers with an
            # empty list and a 200. Reading it as "not beneath" would call
            # every Crop Ontology value wrong, which is the whole failure this
            # check is built to avoid.
            if e.response.status_code != HTTPStatus.NOT_FOUND and not (
                status_did_not_answer(e.response.status_code)
            ):
                logger.warning("OLS4 ancestor lookup error: %s", e)
            return None
        except httpx.RequestError:
            # Logged by _get.
            return None

        terms = data.get("_embedded", {}).get("terms", [])
        if not terms:
            # OLS answers 200 with no ancestors both for a term it does not
            # carry -- every CO_715 value, since OLS does not host that
            # ontology -- and for one that genuinely sits at the top. The two
            # are indistinguishable from here, so neither may be called wrong.
            return None

        wanted = {ancestor.lower(), ancestor_iri.lower()}
        found = any(
            str(t.get("obo_id") or "").lower() in wanted
            or str(t.get("iri") or "").lower() in wanted
            for t in terms
        )
        if not found and _is_truncated(data):
            # A deeper hierarchy than one page: "not on this page" is not the
            # same as "not an ancestor", and guessing would be the false
            # negative this whole check exists to avoid.
            return None
        self._set_cached(cache_key, found)
        return found

    def has_ontology_sync(self: Self, ontology_id: str) -> bool | None:
        """Whether this service hosts ``ontology_id``.

        Three answers, because the third matters: yes, no, and unknown when the
        service will not say. A profile may name a vocabulary this service does
        not carry — OLS4 hosts ``to`` but not ``co_321``, which MIAPPE names
        alongside it — and calling a valid Crop Ontology term "not found"
        because the lookup cannot see that ontology is worse than not checking.

        Args:
            ontology_id: OLS id of the ontology (e.g. ``to``).

        Returns:
            ``True`` if hosted, ``False`` if the service says it is not,
            ``None`` if the service could not be asked.
        """
        cache_key = f"ontology:{ontology_id.lower()}"
        cached = self._get_cached(cache_key)
        if cached is not _MISSING:
            return bool(cached) if cached is not None else None

        try:
            response = self._get(f"{self.base_url}/ontologies/{ontology_id.lower()}")
        except httpx.HTTPError:
            return None

        if response.status_code == HTTPStatus.NOT_FOUND:
            self._set_cached(cache_key, False)
            return False
        if response.status_code >= HTTPStatus.BAD_REQUEST:
            return None

        self._set_cached(cache_key, True)
        return True


@dataclass
class _ConfiguredService:
    """The OLS client this process asks, built on first use.

    Process scope, for the reason :func:`metaseed.services.terms.get_term_source`
    gives: the cache and the rate limiter must cover every request (#697).
    """

    service: OntologyService | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


_configured = _ConfiguredService()


def _is_truncated(payload: dict[str, Any]) -> bool:
    """Whether an OLS4 page reports more elements than it returned."""
    page = payload.get("page") or {}
    try:
        return int(page.get("totalPages", 1)) > 1
    except (TypeError, ValueError):
        return False


def get_ontology_service() -> OntologyService:
    """The OLS client this process is configured with.

    The one the configured term sources ask, built once per process from
    ``METASEED_OLS_BASE_URL``, so its cache and rate limiter are shared by
    every request.

    Returns:
        The process's OntologyService.
    """
    with _configured.lock:
        if _configured.service is None:
            _configured.service = OntologyService()
        return _configured.service


def reset_ontology_service() -> None:
    """Forget the process's OLS client, so the next call reads the configuration again."""
    with _configured.lock:
        _configured.service = None
