"""HTTP client for the FAIRDOM-SEEK JSON:API.

Creates ISA content (Investigations, Studies, Assays) and Samples in a SEEK
instance. Requires ``httpx`` (the ``metaseed[seek]`` extra). An ``httpx.Client``
can be injected for hermetic testing.

Auth is HTTP Basic (``auth=(login, password)``) or an API token
(``token=...``); pass exactly one. The pure JSON:API bodies come from
:mod:`metaseed.seek.payloads`; this client posts them and threads the returned
ids so the hierarchy links up.
"""

from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, TypeVar

try:
    import httpx
except (
    ModuleNotFoundError
) as exc:  # pragma: no cover - exercised only without the extra
    raise ModuleNotFoundError(
        "SEEK support requires httpx. Install with: pip install 'metaseed[seek]'"
    ) from exc

from metaseed import http_retry
from metaseed.seek import payloads

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

_T = TypeVar("_T")

JSONAPI_MEDIA_TYPE = "application/vnd.api+json"
USER_AGENT = "metaseed (+https://github.com/sorenwacker/metaseed)"
_TYPE_SCAN_GAP = 20
# How many type ids Check SEEK reads at once (#532).
_TYPE_SCAN_WORKERS = 8
"""Ids in a row past the highest indexed type that answer nothing before
:meth:`SeekClient.extended_metadata_type_details` stops: nested types are
created after the types of their model version, so they sit near the top."""


def _relates_to_project(row: Mapping[str, Any], project_id: str) -> bool:
    """Whether a JSON:API resource row links to ``project_id`` via ``projects``."""
    projects = row.get("relationships", {}).get("projects", {}).get("data", [])
    return any(str(p.get("id")) == str(project_id) for p in projects)


def target_project_id(
    client: Any, *, requested: str | None, configured: str | None
) -> str:
    """The SEEK project an action writes into.

    The project given for this action, else the one saved in the plugin's
    settings, else the instance's first project. The CLI and the SEEK page
    both decide it here, each passing the project its own settings hold (#805).

    Args:
        client: The SEEK instance, asked for its first project only when needed.
        requested: The project given for this action (``--project``, the page's
            choice); empty means none.
        configured: The project saved in the plugin's settings; empty means none.

    Returns:
        The project id.

    Raises:
        ValueError: If the instance has no project.
    """
    return str(requested or configured or client.default_project_id())


def client_from_settings(
    config: Mapping[str, str],
    *,
    timeout: float = 30.0,
    http_client: httpx.Client | None = None,
) -> SeekClient:
    """Build a :class:`SeekClient` from a stored adapter config.

    ``config`` is the ``get_adapter_config("seek")`` dict: ``url`` (required) and
    an optional ``api_key`` used as a bearer token. A blank ``api_key`` yields an
    unauthenticated client (callers should warn); a blank ``url`` is an error.
    ``timeout`` bounds each request (use a small value for a liveness probe).
    """
    url = (config.get("url") or "").strip()
    if not url:
        raise ValueError("SEEK URL is not configured (set it on the Plugins page)")
    token = (config.get("api_key") or "").strip() or None
    return SeekClient(url, token=token, timeout=timeout, http_client=http_client)


#: Tries of a create or read SEEK refuses while its authorization lags, and the first
#: pause between them (doubling): 2, 4 and 8 s outlast the 5 s SEEK's job
#: runner waits between polls of its queues.
CREATE_ATTEMPTS = 4
LAG_PAUSE_SECONDS = 2
#: SEEK's refusal of a link to a Sample its lookup does not show as visible yet.
_PRIVATE_SAMPLE = "includes a new private sample"


def _authorization_lags(refusal: SeekApiError) -> bool:
    """Whether SEEK refused because its authorization lookup lags a write.

    Its before-filters redirect a JSON request they refuse (a Sample Type not
    yet viewable); its link validation refuses a Sample not yet viewable.
    Neither creates anything, so the request can be sent again.
    """
    if HTTPStatus.MULTIPLE_CHOICES <= refusal.status_code < HTTPStatus.BAD_REQUEST:
        return True
    return (
        refusal.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        and _PRIVATE_SAMPLE in refusal.detail
    )


def _forbidden(refusal: SeekApiError) -> bool:
    """Whether SEEK forbade the request, as it does while its lookup lags."""
    return refusal.status_code == HTTPStatus.FORBIDDEN


def _while_authorization_lags(
    send: Callable[[], _T], lags: Callable[[SeekApiError], bool]
) -> _T:
    """Send a request again while SEEK refuses it as ``lags`` recognises.

    Only for a request that changes nothing when refused. Pauses of 2, 4 and
    8 seconds between the tries; the last refusal is raised.
    """
    for attempt in range(CREATE_ATTEMPTS - 1):
        try:
            return send()
        except SeekApiError as refusal:
            if not lags(refusal):
                raise
        http_retry.pause(LAG_PAUSE_SECONDS * 2**attempt)
    return send()


#: Characters of a refused request kept on its error.
_REQUEST_BODY_LIMIT = 4000


#: How long a write waits for SEEK's answer, at least. A write SEEK completes
#: after the client stopped waiting is on SEEK, and nobody was told of it: the
#: first ISA Assay on a freshly started SEEK 1.18.3 took 32.7 s against the 30 s
#: a read waits (#907, docs/architecture/seek-isa-compliance.md).
WRITE_TIMEOUT = 120.0


class SeekWriteUnanswered(httpx.ReadTimeout):
    """SEEK did not answer a create or update in time, so it may have saved it.

    A ``httpx.ReadTimeout``, so a caller that handles a failed request handles
    this one too; the message says what the timeout leaves open, and its note
    names the request.
    """

    def __init__(
        self, method: str, path: str, seconds: float | None, request: httpx.Request
    ) -> None:
        """Name the unanswered ``method`` ``path`` after ``seconds`` of waiting."""
        waited = f" within {seconds:g} seconds" if seconds else ""
        super().__init__(
            f"SEEK did not answer{waited}, so it may have saved the record all the same",
            request=request,
        )
        self.add_note(f"{method} {path}")


class SeekApiError(RuntimeError):
    """A SEEK request was rejected, carrying what SEEK said was wrong.

    SEEK answers a rejected write with a JSON:API ``errors`` array naming the
    offending attribute. Without it the caller only sees the status code, which
    says a request failed but not which field SEEK refused or why -- leaving no
    way to act on it.
    """

    def __init__(self, response: httpx.Response) -> None:
        self.status_code = response.status_code
        self.detail = _error_detail(response)
        # What was sent, for a refusal that depends on the instance's state and
        # cannot be repeated on demand (#645). A note, not the message: pytest
        # and tracebacks print it, the one line a user sees stays short.
        sent = response.request.content.decode("utf-8", errors="replace")
        self.request_body = sent[:_REQUEST_BODY_LIMIT]
        super().__init__(
            f"SEEK rejected {response.request.method} {response.request.url.path} "
            f"({response.status_code}): {self.detail}"
        )
        if self.request_body:
            self.add_note(f"SEEK refused this request: {self.request_body}")


# SEEK renders a refused form's errors with its error_messages_for helper: a
# div with id error_explanation holding one <li> per message.
_ERROR_LIST = re.compile(r'id="error_explanation".*?<ul>(.*?)</ul>', re.DOTALL)
_LIST_ITEM = re.compile(r"<li>(.*?)</li>", re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def _form_errors(page: str) -> list[str]:
    """The messages of a SEEK page's error list; empty when it has none.

    A refused form (``/isa_assays``, ``/isa_studies``) answers with the whole
    page; its first 500 characters were the ``<head>`` and said nothing.
    """
    found = _ERROR_LIST.search(page)
    if found is None:
        return []
    return [
        " ".join(html.unescape(_TAG.sub("", item)).split())
        for item in _LIST_ITEM.findall(found.group(1))
    ]


def _error_detail(response: httpx.Response) -> str:
    """Summarise SEEK's error body, falling back to the raw text.

    Args:
        response: The rejected response.

    Returns:
        A single line naming each reported problem, or the body when it is not
        the JSON:API shape.
    """
    if response.is_redirect:
        # SEEK's before-filters redirect a JSON request they refuse, e.g. a
        # Sample into a Sample Type its authorization lookup does not show yet.
        return f"redirected to {response.headers.get('location', 'nowhere')}"
    try:
        body = response.json()
    except ValueError:
        messages = _form_errors(response.text)
        if messages:
            return "; ".join(messages)[:500]
        return (response.text or "no response body").strip()[:500]

    errors = body.get("errors") if isinstance(body, dict) else None
    if not errors:
        return str(body)[:500]

    parts = []
    for err in errors:
        if not isinstance(err, dict):
            parts.append(str(err))
            continue
        where = (err.get("source") or {}).get("pointer") or err.get("title") or ""
        what = err.get("detail") or err.get("title") or ""
        parts.append(f"{where}: {what}".strip(": ") if where else str(what))
    return "; ".join(p for p in parts if p)[:500]


class SeekClient:
    """Minimal read/write client for the SEEK JSON:API."""

    def __init__(
        self,
        base_url: str,
        *,
        auth: tuple[str, str] | None = None,
        token: str | None = None,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        """Initialize the client.

        Args:
            base_url: SEEK root URL, e.g. ``http://localhost:3001``.
            auth: ``(login, password)`` for HTTP Basic auth.
            token: API token for bearer auth (alternative to ``auth``).
            timeout: How long a read waits, in seconds; a write waits
                :data:`WRITE_TIMEOUT` where that is longer. Ignored when
                ``http_client`` is provided.
            http_client: Optional pre-configured ``httpx.Client`` (e.g. a mock
                transport for tests).
        """
        self._base_url = base_url.rstrip("/")
        self._auth = auth
        self._token = token
        self._timeout = timeout
        self._http_client = http_client

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": JSONAPI_MEDIA_TYPE,
            "Content-Type": JSONAPI_MEDIA_TYPE,
            "User-Agent": USER_AGENT,
        }

    def _send(
        self, method: str, path: str, *, headers: Mapping[str, str], **kwargs: Any
    ) -> httpx.Response:
        """Issue one HTTP request, using the injected client or a short-lived one.

        The two encodings this client speaks -- JSON:API and the form bodies the
        ISA endpoints require -- differ only in headers and body, so the auth and
        client-lifetime handling lives here rather than being duplicated per
        encoding. The API token is attached here for the same reason: a caller
        that reached SEEK through this method without it was served the
        anonymous view — which silently drops what the public cannot see —
        rather than an auth error.
        """
        if self._token and "Authorization" not in headers:
            headers = {**headers, "Authorization": f"Bearer {self._token}"}
        url = f"{self._base_url}{path}"
        waits = self._timeout if method == "GET" else max(self._timeout, WRITE_TIMEOUT)
        try:
            if self._http_client is not None:
                return self._http_client.request(
                    method, url, headers=headers, auth=self._auth, **kwargs
                )
            with httpx.Client(timeout=waits) as client:
                return client.request(
                    method, url, headers=headers, auth=self._auth, **kwargs
                )
        except httpx.ReadTimeout as exc:
            # Sent in full and not answered: a create or update may be on SEEK
            # all the same (#907). A read or a delete leaves nothing to report.
            if method not in ("POST", "PUT", "PATCH"):
                raise
            waited = (
                self._http_client.timeout.read
                if self._http_client is not None
                else waits
            )
            raise SeekWriteUnanswered(method, path, waited, exc.request) from exc

    def _request(
        self, method: str, path: str, *, json: Mapping[str, Any] | None = None
    ) -> Any:
        """Issue a request and return the parsed JSON body (``{}`` if empty)."""
        response = self._send(method, path, headers=self._headers(), json=json)
        if not response.is_success:
            # SEEK answers a rejected write with a JSON:API ``errors`` array
            # naming the offending attribute. Raising the bare status turned
            # every failure into an unactionable "422 Unprocessable Content".
            raise SeekApiError(response) from None
        return response.json() if response.content else {}

    def get(self, path: str) -> Any:
        """GET ``path`` and return the parsed JSON body.

        A read SEEK forbids is tried again: a record written moments before is
        forbidden while SEEK's authorization lookup lags, and a read changes
        nothing (docs/architecture/seek-isa-compliance.md).
        """
        return _while_authorization_lags(lambda: self._request("GET", path), _forbidden)

    def _form_request(self, path: str, pairs: Sequence[tuple[str, str]]) -> str:
        """POST form-encoded ``pairs`` to an ISA endpoint; return the new record id.

        ``/isa_studies`` and ``/isa_assays`` back SEEK's web forms. Their JSON
        branch is unreachable -- ``check_json_id_type`` demands a JSON:API
        ``data`` member and ``convert_json_params`` then drops the ``isa_*`` key
        -- so the body must be form-encoded and the request must not ask for
        JSON. Success is a 302 whose ``Location`` carries ``item_id``; a
        rejection renders the form again as HTML, which is raised rather than
        returned so a caller cannot attach samples to an assay that was never
        created.
        """
        headers = {
            "Accept": "text/html",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": USER_AGENT,
        }
        body = "&".join(str(httpx.QueryParams({key: value})) for key, value in pairs)
        response = self._send(
            "POST", path, headers=headers, content=body, follow_redirects=False
        )
        if response.status_code not in (301, 302, 303):
            raise SeekApiError(response) from None
        item_id = httpx.URL(response.headers.get("Location", "")).params.get("item_id")
        if not item_id:
            raise ValueError(f"SEEK accepted POST {path} but returned no item_id")
        return str(item_id)

    def isa_tag_ids(self) -> dict[str, str]:
        """ISA tag title -> id, as an ISA-compliant Sample Type attribute needs.

        Attributes take ``isa_tag_id``, but the numeric ids are per-instance, so
        they are resolved by title against the instance being written to.
        """
        return {
            row["attributes"]["title"]: str(row["id"])
            for row in self.get("/isa_tags").get("data", [])
        }

    def template_ids_per_title(self) -> dict[str, list[str]]:
        """ISA Template title -> the ids of every Template carrying it.

        SEEK's ISA-JSON exporter reads a Sample Type's Template to tell an assay
        data file from an assay material, so a Sample Type without one cannot be
        exported however correct its attributes are. All ids are kept: SEEK
        allows several Templates of one title, and choosing one of them picked
        the oldest (#499); :func:`~metaseed.seek.templates.find_template_id`
        refuses such a title instead.
        """
        ids: dict[str, list[str]] = {}
        for row in self.get("/templates").get("data", []):
            title = (row.get("attributes") or {}).get("title")
            if title:
                ids.setdefault(title, []).append(str(row["id"]))
        return ids

    def template_ids_by_title(self) -> dict[str, str]:
        """ISA Template title -> one id, for a host that asks which are installed.

        Kept for metaseed-hub's SEEK page, which reads only the titles. A title
        several Templates carry maps to one of them; look a Template up with
        :meth:`template_ids_per_title` and ``find_template_id`` instead.
        """
        return {title: ids[0] for title, ids in self.template_ids_per_title().items()}

    def template_attribute_ids(self, template_id: str) -> dict[str, str]:
        """An installed ISA Template's attribute titles -> ids.

        The JSON:API serializes a Template without its attributes; the form
        helper ``POST /templates/{id}/template_attributes`` lists them (id and
        title only) and answers a token like every other route.
        """
        response = self._send(
            "POST",
            f"/templates/{template_id}/template_attributes",
            headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        )
        if not response.is_success:
            raise SeekApiError(response) from None
        return {row["title"]: str(row["id"]) for row in response.json() or []}

    def extended_metadata_type_ids(self) -> dict[str, str]:
        """Extended Metadata Type title -> id, for the top-level types.

        The index serves only the types an Investigation, Study or Assay can
        carry directly; a nested (linked) type is reached through the attribute
        that links to it, see :meth:`extended_metadata_attributes`.
        """
        return {
            row["attributes"]["title"]: str(row["id"])
            for row in self.get("/extended_metadata_types").get("data", [])
        }

    def extended_metadata_attributes(
        self, type_id: str
    ) -> dict[str, tuple[str | None, str]]:
        """A type's attribute titles -> (nested type id or None, attribute type title).

        The type title tells a value-carrying attribute from one that references
        a SEEK record (``Registered Data file``, ``Registered Sample`` ...),
        which no plain value can fill.
        """
        detail = self.get(f"/extended_metadata_types/{type_id}").get("data", {})
        attributes = detail.get("attributes", {}).get("extended_metadata_attributes")
        return {
            a["title"]: (
                (
                    str(a["linked_extended_metadata_type_id"])
                    if a.get("linked_extended_metadata_type_id")
                    else None
                ),
                str((a.get("sample_attribute_type") or {}).get("title") or ""),
            )
            for a in attributes or []
        }

    def extended_metadata_type_details(self) -> list[dict[str, Any]]:
        """Every Extended Metadata Type with its attributes, nested ones included.

        The index leaves nested types out, so types are read by id, from 1 to
        the highest indexed id and on until ``_TYPE_SCAN_GAP`` ids past the last
        type found answer nothing, ``_TYPE_SCAN_WORKERS`` ids at a time. Each
        entry is ``{id, title, supported_type, enabled, attributes}``, an
        attribute ``{title, type, vocabulary_id, linked_id, pid}``; SEEK
        identifies a FAIR Data Station type by its attributes' PIDs.
        """
        indexed = [int(i) for i in self.extended_metadata_type_ids().values()]
        highest = max(indexed, default=0)
        found: dict[int, dict[str, Any]] = {}
        next_id, last_found = 1, 0
        # SEEK lists no nested types and states no highest id, so every id is
        # read; reading them one after another cost a round trip per type
        # (#532). A batch of ids is read at once, and the scan ends after a
        # batch that leaves _TYPE_SCAN_GAP ids past the last type found empty.
        with ThreadPoolExecutor(max_workers=_TYPE_SCAN_WORKERS) as pool:
            while next_id <= highest or next_id - last_found <= _TYPE_SCAN_GAP:
                batch = range(next_id, next_id + _TYPE_SCAN_WORKERS)
                for type_id, detail in zip(
                    batch, pool.map(self._type_detail, batch), strict=True
                ):
                    if detail is not None:
                        found[type_id] = detail
                        last_found = type_id
                next_id = batch.stop
        return [found[i] for i in sorted(found)]

    def _type_detail(self, type_id: int) -> dict[str, Any] | None:
        """One Extended Metadata Type by id, or None when SEEK has none."""
        try:
            data = self.get(f"/extended_metadata_types/{type_id}").get("data", {})
        except SeekApiError:
            return None
        attributes = data.get("attributes", {})
        return {
            "id": str(data.get("id", type_id)),
            "title": attributes.get("title"),
            "supported_type": attributes.get("supported_type"),
            "enabled": bool(attributes.get("enabled", True)),
            "attributes": [
                {
                    "title": a.get("title"),
                    "type": (a.get("sample_attribute_type") or {}).get("title"),
                    "vocabulary_id": a.get("sample_controlled_vocab_id"),
                    "linked_id": a.get("linked_extended_metadata_type_id"),
                    "pid": a.get("pid"),
                }
                for a in attributes.get("extended_metadata_attributes") or []
            ],
        }

    def controlled_vocab_ids_by_title(self) -> dict[str, list[str]]:
        """Vocabulary title -> ids; titles are not unique in SEEK."""
        ids: dict[str, list[str]] = {}
        for row in self.get("/sample_controlled_vocabs").get("data", []):
            ids.setdefault(row["attributes"].get("title"), []).append(str(row["id"]))
        return ids

    def controlled_vocab_terms(self, vocabulary_id: str) -> list[str]:
        """A vocabulary's term labels, in order."""
        attributes = (
            self.get(f"/sample_controlled_vocabs/{vocabulary_id}")
            .get("data", {})
            .get("attributes", {})
        )
        terms = attributes.get("sample_controlled_vocab_terms_attributes") or []
        return [str(t.get("label")) for t in terms]

    def create_isa_study(
        self,
        *,
        title: str,
        investigation_id: str,
        source_title: str,
        source_attributes: Sequence[Mapping[str, Any]],
        collection_title: str,
        collection_attributes: Sequence[Mapping[str, Any]],
        source_template_id: str | None = None,
        collection_template_id: str | None = None,
        sharing: str | None = None,
        extended_metadata: tuple[str, Mapping[str, Any]] | None = None,
        description: str | None = None,
        experimentalists: str | None = None,
    ) -> str:
        """Create a Study with its Source and Sample Collection types; return its id.

        A Study is ISA-JSON compliant only once it owns these two Sample Types,
        so they are created with it rather than attached afterwards -- the
        JSON:API cannot attach them at all, since ``study_ids`` is not permitted
        on ``POST /sample_types``.
        """
        return self._form_request(
            "/isa_studies",
            payloads.isa_study_form(
                title=title,
                investigation_id=investigation_id,
                source_title=source_title,
                source_attributes=source_attributes,
                collection_title=collection_title,
                collection_attributes=collection_attributes,
                source_template_id=source_template_id,
                collection_template_id=collection_template_id,
                sharing=sharing,
                extended_metadata=extended_metadata,
                description=description,
                experimentalists=experimentalists,
            ),
        )

    def study_sample_type_ids(self, study_id: str) -> dict[str, str]:
        """A Study's Sample Types as title -> id.

        Keyed by title rather than position: ``GET /studies/{id}/sample_types``
        does not preserve ``study.sample_types`` order, so the Source type cannot
        be told from the Sample Collection type by where it appears. The caller
        created both and knows the titles it used.
        """
        return {
            row["attributes"]["title"]: str(row["id"])
            for row in self.get(f"/studies/{study_id}/sample_types").get("data", [])
        }

    def assay_sample_type_ids(self, assay_id: str) -> dict[str, str]:
        """An Assay's Sample Types as title -> id.

        Read from the sub-route because the assay resource omits ``sample_types``
        from its ``relationships`` block, which makes the association look absent
        when it is not.
        """
        return {
            row["attributes"]["title"]: str(row["id"])
            for row in self.get(f"/assays/{assay_id}/sample_types").get("data", [])
        }

    def sample_type_input_type_id(self, sample_type_id: str) -> str | None:
        """The Sample Type ``sample_type_id`` takes its inputs from, as SEEK holds it.

        The input is the attribute SEEK titles ``Input (<predecessor's title
        attribute>)``; a Source type has none.
        """
        attributes = self.get(f"/sample_types/{sample_type_id}")["data"]["attributes"]
        for attribute in attributes.get("sample_attributes", []):
            linked = attribute.get("linked_sample_type_id")
            if linked is not None and str(attribute.get("title", "")).startswith(
                "Input"
            ):
                return str(linked)
        return None

    def create_isa_assay(
        self,
        *,
        title: str,
        study_id: str,
        assay_class_id: int,
        assay_type_uri: str | None = None,
        assay_stream_id: str | None = None,
        input_sample_type_id: str | None = None,
        sample_type_title: str | None = None,
        sample_type_attributes: Sequence[Mapping[str, Any]] | None = None,
        sample_type_template_id: str | None = None,
        sharing: str | None = None,
        extended_metadata: tuple[str, Mapping[str, Any]] | None = None,
        description: str | None = None,
    ) -> str:
        """Create an assay stream, or an assay within one; return its id.

        ``POST /assays`` cannot do this: ``assay_stream_id`` is absent from its
        permitted params and from the ``assayPost`` schema, so it answers 200 and
        discards the link, leaving an assay that belongs to no stream.
        """
        return self._form_request(
            "/isa_assays",
            payloads.isa_assay_form(
                title=title,
                study_id=study_id,
                assay_class_id=assay_class_id,
                assay_type_uri=assay_type_uri or payloads.DEFAULT_ASSAY_TYPE_URI,
                assay_stream_id=assay_stream_id,
                input_sample_type_id=input_sample_type_id,
                sample_type_title=sample_type_title,
                sample_type_attributes=sample_type_attributes,
                sample_type_template_id=sample_type_template_id,
                sharing=sharing,
                extended_metadata=extended_metadata,
                description=description,
            ),
        )

    def set_assay_tags(self, assay_id: str, tags: Sequence[str]) -> None:
        """Set an Assay's tags, which SEEK's ISA Assay form does not take."""
        self._request(
            "PATCH",
            f"/assays/{assay_id}",
            json=payloads.assay_tags_payload(assay_id, tags),
        )

    def delete(self, path: str) -> None:
        """DELETE ``path``.

        Every other method here writes or reads; without this, a caller that
        creates resources has no supported way to remove them again, which is
        what a test fixture tearing down its own records needs. A delete SEEK
        forbids is sent again: SEEK decides it from the authorization lookup
        that lags a write, and a refused delete removes nothing (#889).
        """
        _while_authorization_lags(lambda: self._request("DELETE", path), _forbidden)

    def _create(self, path: str, document: Mapping[str, Any]) -> str:
        """POST a JSON:API document and return the created resource id.

        A create SEEK refuses because its authorization lookup has not caught up
        with an earlier write is sent again after a pause; nothing was created
        (docs/architecture/seek-isa-compliance.md, "Authorization that lags
        behind a write").
        """
        return _while_authorization_lags(
            lambda: self._post_new(path, document), _authorization_lags
        )

    def _post_new(self, path: str, document: Mapping[str, Any]) -> str:
        body = self._request("POST", path, json=document)
        return str(body["data"]["id"])

    # -- resource creation -------------------------------------------------

    def default_project_id(self) -> str:
        """Return the id of the first project on the instance."""
        projects = self.get("/projects").get("data", [])
        if not projects:
            raise ValueError("SEEK instance has no projects to attach content to")
        return str(projects[0]["id"])

    def current_person(self) -> str | None:
        """The name of the account the credentials act as; None when anonymous.

        SEEK answers a request with a key it does not know as an anonymous one,
        so only this request tells a wrong key from a working one (#653).
        """
        try:
            person = self.get("/people/current")["data"]
        except SeekApiError as refusal:
            if refusal.status_code == HTTPStatus.NOT_FOUND:
                return None
            raise
        return str(person["attributes"].get("title") or person["id"])

    def list_projects(self) -> list[tuple[str, str]]:
        """Return ``(id, title)`` for every project (for a UI selector)."""
        return [
            (str(row["id"]), str(row["attributes"].get("title", row["id"])))
            for row in self.get("/projects").get("data", [])
        ]

    def sample_attribute_type_id(self, title: str) -> str:
        """Resolve a base sample-attribute-type id by its title (e.g. 'String').

        Ids are instance-assigned, so look them up rather than hard-coding.
        """
        for row in self.get("/sample_attribute_types").get("data", []):
            if row["attributes"].get("title") == title:
                return str(row["id"])
        raise ValueError(f"no sample attribute type titled {title!r}")

    def create_investigation(
        self,
        *,
        title: str,
        project_id: str,
        description: str | None = None,
        isa_json_compliant: bool = False,
        sharing: str | None = None,
    ) -> str:
        """Create an Investigation under ``project_id``; return its id."""
        return self._create(
            "/investigations",
            payloads.investigation_payload(
                title=title,
                project_id=project_id,
                description=description,
                isa_json_compliant=isa_json_compliant,
                sharing=sharing,
            ),
        )

    def create_study(
        self, *, title: str, investigation_id: str, description: str | None = None
    ) -> str:
        """Create a Study under ``investigation_id``; return its id."""
        return self._create(
            "/studies",
            payloads.study_payload(
                title=title,
                investigation_id=investigation_id,
                description=description,
            ),
        )

    def create_sample_type(
        self, *, title: str, project_id: str, attributes: list[dict[str, Any]]
    ) -> str:
        """Create a Sample Type under ``project_id``; return its id."""
        return self._create(
            "/sample_types",
            payloads.sample_type_payload(
                title=title, project_id=project_id, attributes=attributes
            ),
        )

    def create_sample(
        self,
        *,
        sample_type_id: str,
        project_id: str,
        data: dict[str, Any],
        assay_ids: Sequence[str] | None = None,
        study_id: str | None = None,
    ) -> str:
        """Create a Sample of ``sample_type_id``; return its id.

        ``assay_ids`` links the Sample into the ISA tree. Omitting it leaves the
        Sample reachable only through the project's sample list.
        """
        return self._create(
            "/samples",
            payloads.sample_payload(
                sample_type_id=sample_type_id,
                project_id=project_id,
                data=data,
                assay_ids=assay_ids,
                study_id=study_id,
            ),
        )

    def create_data_file(
        self,
        *,
        title: str,
        project_id: str,
        url: str,
        original_filename: str,
        description: str | None = None,
        assay_ids: list[str | int] | None = None,
    ) -> str:
        """Register a remote Data File (external content by URL); return its id."""
        return self._create(
            "/data_files",
            payloads.data_file_payload(
                title=title,
                project_id=project_id,
                url=url,
                original_filename=original_filename,
                description=description,
                assay_ids=assay_ids,
            ),
        )

    def create_sop(
        self,
        *,
        title: str,
        project_id: str,
        url: str,
        original_filename: str,
        description: str | None = None,
        assay_ids: list[str | int] | None = None,
    ) -> str:
        """Register a remote SOP (its document by URL); return its id."""
        return self._create(
            "/sops",
            payloads.sop_payload(
                title=title,
                project_id=project_id,
                url=url,
                original_filename=original_filename,
                description=description,
                assay_ids=assay_ids,
            ),
        )

    def create_controlled_vocab(
        self,
        *,
        title: str,
        terms: list[dict[str, Any]],
        description: str | None = None,
        source_ontology: str | None = None,
        ols_root_term_uris: str | None = None,
    ) -> str:
        """Create a Controlled Vocabulary (with its terms); return its id."""
        return self._create(
            "/sample_controlled_vocabs",
            payloads.controlled_vocab_payload(
                title=title,
                terms=terms,
                description=description,
                source_ontology=source_ontology,
                ols_root_term_uris=ols_root_term_uris,
            ),
        )

    # -- idempotency lookups ----------------------------------------------

    def find_investigation_id_by_title(
        self, title: str, *, project_id: str
    ) -> str | None:
        """An existing Investigation with ``title`` in ``project_id``, if any.

        Pushing the same dataset twice created a second copy of everything,
        because nothing looked for what the first push had made. Titles are how
        SEEK's own interface distinguishes these records, and the same rule the
        Sample Type lookup already used.
        """
        for listed in self.get("/investigations").get("data", []):
            if listed["attributes"].get("title") != title:
                continue
            # The list view carries no ``projects`` relationship, so a title
            # match is confirmed against the item, which does (#260).
            row = (
                listed
                if "relationships" in listed
                else self.get(f"/investigations/{listed['id']}").get("data", listed)
            )
            if _relates_to_project(row, project_id):
                return str(row["id"])
        return None

    def find_study_id_by_title(
        self, title: str, *, investigation_id: str
    ) -> str | None:
        """An existing Study with ``title`` under ``investigation_id``, if any."""
        return self._find_child("/studies", title, "investigation", investigation_id)

    def find_assay_id_by_title(self, title: str, *, study_id: str) -> str | None:
        """An existing Assay with ``title`` under ``study_id``, if any."""
        return self._find_child("/assays", title, "study", study_id)

    def _find_child(
        self, path: str, title: str, relation: str, parent_id: str
    ) -> str | None:
        """The id of a record at ``path`` titled ``title`` under ``parent_id``.

        The list view carries the parent relationship for studies and assays; a
        row whose relationship is absent is confirmed against its detail rather
        than assumed to match, so a same-titled record in another investigation
        is never reused.
        """
        for row in self.get(path).get("data", []):
            if row["attributes"].get("title") != title:
                continue
            related = ((row.get("relationships") or {}).get(relation) or {}).get("data")
            if related is None:
                detail = self.get(f"{path}/{row['id']}").get("data", {})
                related = ((detail.get("relationships") or {}).get(relation) or {}).get(
                    "data"
                )
            if related and str(related.get("id")) == str(parent_id):
                return str(row["id"])
        return None

    def find_sample_id_by_title(self, title: str, *, sample_type_id: str) -> str | None:
        """An existing Sample with ``title`` of ``sample_type_id``, if any."""
        for row in self.get(f"/sample_types/{sample_type_id}/samples").get("data", []):
            attributes = row.get("attributes") or {}
            if attributes.get("title") == title:
                return str(row["id"])
            values = attributes.get("attribute_map") or {}
            if values.get("Title") == title:
                return str(row["id"])
        return None

    def sample_values(self, sample_id: str) -> dict[str, Any]:
        """The attribute values of an existing Sample, by attribute title."""
        attributes = (
            self.get(f"/samples/{sample_id}").get("data", {}).get("attributes") or {}
        )
        return dict(attributes.get("attribute_map") or {})

    def record_attributes(self, collection: str, record_id: str) -> dict[str, Any]:
        """The attributes SEEK holds for one record of ``collection``.

        ``collection`` is the JSON:API path, such as ``investigations``,
        ``studies`` or ``assays``; a re-push compares the description and
        ``extended_attributes`` read here with what it would have sent.
        """
        data = self.get(f"/{collection}/{record_id}").get("data", {})
        return dict(data.get("attributes") or {})

    def find_sample_type_id_by_title(
        self, title: str, *, project_id: str | None = None
    ) -> str | None:
        """Return an existing Sample Type id matching ``title`` (else ``None``).

        When ``project_id`` is given, only a sample type attached to that project
        matches — titles are unique per project, not globally. SEEK's
        ``/sample_types`` *list* omits the ``projects`` relationship (it is only on
        the single-resource view), so a title match is confirmed against the
        resource detail when the list row can't prove the project.
        """
        for row in self.get("/sample_types").get("data", []):
            if row["attributes"].get("title") != title:
                continue
            if project_id is None or _relates_to_project(row, project_id):
                return str(row["id"])
            detail = self.get(f"/sample_types/{row['id']}").get("data", {})
            if _relates_to_project(detail, project_id):
                return str(row["id"])
        return None

    def find_data_file_id_by_title(self, title: str, *, project_id: str) -> str | None:
        """An existing Data File titled ``title`` in ``project_id``, if any."""
        return self._find_asset_id_by_title("data_files", title, project_id)

    def find_sop_id_by_title(self, title: str, *, project_id: str) -> str | None:
        """An existing SOP titled ``title`` in ``project_id``, if any."""
        return self._find_asset_id_by_title("sops", title, project_id)

    def _find_asset_id_by_title(
        self, resource: str, title: str, project_id: str
    ) -> str | None:
        """An asset of ``resource`` titled ``title`` in ``project_id``, if any.

        The list omits the ``projects`` relationship, so a title match is
        confirmed against the item, as for Sample Types.
        """
        for row in self.get(f"/{resource}").get("data", []):
            if row["attributes"].get("title") != title:
                continue
            detail = self.get(f"/{resource}/{row['id']}").get("data", {})
            if _relates_to_project(detail, project_id):
                return str(row["id"])
        return None

    def find_controlled_vocab_id_by_title(self, title: str) -> str | None:
        """Return an existing Controlled Vocabulary id matching ``title``.

        Controlled Vocabularies are instance-global in SEEK (not per-project), so
        this matches on title alone.
        """
        for row in self.get("/sample_controlled_vocabs").get("data", []):
            if row["attributes"].get("title") == title:
                return str(row["id"])
        return None
