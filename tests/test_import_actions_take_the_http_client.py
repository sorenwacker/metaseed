"""Every declared import action makes its requests through the caller's client (#495).

A host that decides which addresses metaseed may contact (the hub refuses
private networks for a BrAPI URL a user typed) puts that check in the client's
transport. An import action that opens its own connections goes around it.
Each plugin's own tests import a whole record through a given client with
outside connections blocked; this gate holds every declared import action,
including one a new plugin adds, to the keyword and its first request.
"""

from __future__ import annotations

import httpx
import pytest

from metaseed import adapters

IMPORT_ACTIONS = [
    action
    for adapter in adapters.ADAPTERS
    for action in adapter.actions
    if action.kind == "import"
]


class _ReachedError(Exception):
    """Raised by the caller's transport: the request went through it."""


def _refuse(request: httpx.Request) -> httpx.Response:
    raise _ReachedError(str(request.url))


def test_every_adapter_declaring_an_import_is_covered() -> None:
    assert {a.key for a in IMPORT_ACTIONS} >= {
        "ena-import",
        "pride-import",
        "metabolights-import",
        "brapi-import",
    }


@pytest.mark.parametrize("action", IMPORT_ACTIONS, ids=lambda a: a.key)
def test_the_import_asks_through_the_given_client(action: adapters.Action) -> None:
    importer = action.resolve()
    client = httpx.Client(transport=httpx.MockTransport(_refuse))

    with pytest.raises(_ReachedError):
        importer(action.input_placeholder, http_client=client)


@pytest.mark.parametrize("action", IMPORT_ACTIONS, ids=lambda a: a.key)
def test_a_client_and_an_http_client_together_are_refused(
    action: adapters.Action,
) -> None:
    """With both, one would be ignored, and it might be the guarded one."""
    importer = action.resolve()
    client = httpx.Client(transport=httpx.MockTransport(_refuse))

    with pytest.raises(ValueError, match="not both"):
        importer(action.input_placeholder, client=object(), http_client=client)
