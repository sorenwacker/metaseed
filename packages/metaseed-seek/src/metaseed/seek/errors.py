"""What a SEEK instance's refusal or silence tells a caller.

:class:`SeekApiError` carries what SEEK said was wrong with a rejected request;
:class:`SeekWriteUnanswered` says a create or update SEEK did not answer in
time may still have been saved (docs/architecture/exceptions.md).
"""

from __future__ import annotations

import html
import re

import httpx

#: Characters of a refused request kept on its error.
_REQUEST_BODY_LIMIT = 4000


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
