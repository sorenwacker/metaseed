"""Every action that changes the session or a dataset is posted (#656).

``LocalRequestGuard`` refuses a cross-site request only for the methods that
write; a GET goes through from any page. These actions used to be GET links:
any website could load an example over the user's, discard a Spec Builder
draft or switch the open profile.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from metaseed.ui.app import create_app
from metaseed.ui.datasets import get_current_dataset_name
from metaseed.ui.state import AppState

POSTED = [
    "/load-example/miappe/1.2",
    "/spec-builder/new",
    "/spec-builder/reset",
    "/spec-builder/clone/miappe/1.2",
]
NEW_DATASET = {"profile": "miappe", "version": "1.2", "dataset": "test-posted"}


@pytest.mark.parametrize("path", POSTED)
def test_a_get_does_not_reach_the_action(path: str) -> None:
    client = TestClient(create_app(AppState()))

    assert client.get(path, follow_redirects=False).status_code == 405


def test_the_name_step_posts_the_new_dataset() -> None:
    client = TestClient(create_app(AppState()))

    page = client.get(
        "/new-dataset/name", params={"profile": "miappe", "version": "1.2"}
    ).text

    assert 'hx-post="/new-dataset"' in page
    assert 'hx-get="/form/' not in page


def test_a_posted_new_dataset_opens_its_root_form() -> None:
    state = AppState()
    client = TestClient(create_app(state))

    page = client.post("/new-dataset", data=NEW_DATASET)

    assert page.status_code == 200
    assert "New Investigation" in page.text
    assert get_current_dataset_name(state) == "test-posted"
    assert (state.profile, state.version) == ("miappe", "1.2")


def test_the_form_route_no_longer_switches_the_profile() -> None:
    state = AppState()
    client = TestClient(create_app(state))
    client.post("/new-dataset", data=NEW_DATASET)

    client.get("/form/Investigation", params={**NEW_DATASET, "profile": "isa"})

    assert (state.profile, get_current_dataset_name(state)) == ("miappe", "test-posted")


@pytest.mark.parametrize(
    ("page", "action"),
    [
        ("/new-dataset", "/load-example/miappe/1.2"),
        ("/spec-builder/", "/spec-builder/new"),
        ("/spec-builder/", "/spec-builder/clone/miappe/1.2"),
    ],
)
def test_the_interface_posts_its_links(page: str, action: str) -> None:
    html = TestClient(create_app(AppState())).get(page).text
    link = re.compile(
        rf'<a(?=[^>]*\bhref="{re.escape(action)}")(?=[^>]*\bdata-post\b)[^>]*>'
    )

    assert link.search(html), f"no posted link to {action} on {page}"


def test_the_profile_is_chosen_only_by_starting_a_new_dataset() -> None:
    # A route that switched the profile and cleared the session had no caller
    # left once New Dataset posted its standard; unreachable, it was removed.
    client = TestClient(create_app(AppState()))

    assert client.post("/profile/isa", follow_redirects=False).status_code == 404
