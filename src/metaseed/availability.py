"""Whether a failed request was answered: the one rule (#708).

A failed request either says something about what was asked -- an accession
that does not exist, credentials that were refused -- or only that the service
did not answer. The second must never be reported as the first: someone else's
downtime is not a verdict on the user's identifier or credentials. The retry
loop, the importer outcome and the connection checks all ask this module, so
they cannot disagree about a rate-limited (``429``) answer again.
"""

from __future__ import annotations

from http import HTTPStatus

import httpx


def status_did_not_answer(status: int) -> bool:
    """Whether an HTTP status says the service did not answer the question.

    ``429`` (rate limited) and every ``5xx``: the service was busy or broken,
    and asked again later it may well answer.
    """
    return (
        status == HTTPStatus.TOO_MANY_REQUESTS
        or status >= HTTPStatus.INTERNAL_SERVER_ERROR
    )


def service_did_not_answer(exc: BaseException) -> bool:
    """Whether ``exc`` means the service did not answer, rather than judged.

    A transport failure (a name that did not resolve, a refused connection, a
    timeout), or an error response whose status :func:`status_did_not_answer`
    names. The status is read from ``exc.response.status_code``
    (``httpx.HTTPStatusError``) or from ``exc.status_code``, which the hub's and
    SEEK's own API errors carry.
    """
    if isinstance(exc, httpx.TransportError):
        return True
    status = getattr(exc, "status_code", None)
    if not isinstance(status, int):
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return isinstance(status, int) and status_did_not_answer(status)
