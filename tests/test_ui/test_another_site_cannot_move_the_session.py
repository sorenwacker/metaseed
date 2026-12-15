"""Another site's page cannot change the session through a GET (#706).

The guard checked the ``Origin`` of state-changing methods only, on the rule
that a GET only reads. Twenty-three GET handlers do not: opening a form or a
nested table moves the session's editing position, opening a dataset replaces
the open one, the Spec Builder creates its draft on first read. A page
elsewhere reached all of them with an image tag. The guard now refuses every
request a browser marks as cross-site, except a link to the start page.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from metaseed.ui.app import create_app
from metaseed.ui.dataset_manager import resolve_dataset_manager
from metaseed.ui.state import AppState

#: What a browser sends for ``<img src="http://127.0.0.1:8080/...">`` on
#: another site's page.
IMAGE_FROM_ANOTHER_SITE = {
    "Sec-Fetch-Site": "cross-site",
    "Sec-Fetch-Mode": "no-cors",
    "Sec-Fetch-Dest": "image",
}
#: What it sends when the user follows a link on another site's page.
LINK_FROM_ANOTHER_SITE = {
    "Sec-Fetch-Site": "cross-site",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Dest": "document",
}
#: Another port on localhost is the same site, but not the interface.
IMAGE_FROM_ANOTHER_PORT = {**IMAGE_FROM_ANOTHER_SITE, "Sec-Fetch-Site": "same-site"}


@pytest.fixture
def editing() -> tuple[AppState, TestClient]:
    """The ISA example open, its root record in the form."""
    state = AppState()
    app = create_app(state)
    client = TestClient(app, follow_redirects=False)
    assert client.post("/load-example/isa/1.0").status_code in (200, 303)
    manager = resolve_dataset_manager(app, state)
    manager.save_dataset("test-other")
    manager.save_dataset("test-guarded")
    root = next(n for n in state.nodes_by_id.values() if n.parent_id is None)
    assert client.get(f"/form/{root.entity_type}/{root.id}").status_code == 200
    return state, client


@pytest.mark.parametrize(
    "headers",
    [IMAGE_FROM_ANOTHER_SITE, IMAGE_FROM_ANOTHER_PORT, LINK_FROM_ANOTHER_SITE],
    ids=["image", "another-port", "link"],
)
def test_a_form_opened_from_another_site_is_refused(editing, headers) -> None:
    state, client = editing
    before = (state.editing_node_id, dict(state.current_nested_items))

    response = client.get("/form/Study", headers=headers)

    assert response.status_code == 403
    assert (state.editing_node_id, dict(state.current_nested_items)) == before


def test_a_dataset_opened_from_another_site_is_refused(editing) -> None:
    state, client = editing
    open_before = state._current_dataset
    assert open_before == "test-guarded"

    response = client.get("/dataset/test-other/edit", headers=LINK_FROM_ANOTHER_SITE)

    assert response.status_code == 403
    assert state._current_dataset == open_before


def test_a_link_to_the_start_page_still_opens_it(editing) -> None:
    _, client = editing

    assert client.get("/", headers=LINK_FROM_ANOTHER_SITE).status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors"},
        {"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate"},
    ],
    ids=["no-header", "own-page", "typed-address"],
)
def test_the_interface_s_own_requests_pass(editing, headers) -> None:
    _, client = editing

    assert client.get("/form/Study", headers=headers).status_code == 200


def test_a_link_to_the_start_page_of_a_mounted_app_still_opens_it() -> None:
    from starlette.applications import Starlette
    from starlette.routing import Mount

    host = Starlette(routes=[Mount("/metaseed", app=create_app(AppState()))])
    client = TestClient(host)

    response = client.get("/metaseed/", headers=LINK_FROM_ANOTHER_SITE)

    assert response.status_code == 200
