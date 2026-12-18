"""Saving a nested form finds its row where that form sits, at any depth (#828).

Saving resolved the row like opening one: the top of the edit stack when it is
the parent type, else the open record's rows. A form two levels down is the top
of the stack itself, so the save looked in the open record's rows and answered
404 "Row not found".
"""

from __future__ import annotations

import ast
import inspect
import textwrap

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.ui.routes import nested


@pytest.fixture
def web() -> TestClient:
    client = TestClient(
        create_app(AppState(profile="miappe", version="1.2")),
        base_url="http://localhost",
    )
    client.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "INV-1", "title": "T"},
    )
    client.app.state.ui_state.current_nested_items["studies"] = [
        {
            "unique_id": "STU-1",
            "title": "S",
            "observation_units": [
                {"unique_id": "OU-1", "samples": [{"unique_id": "SAM-1"}]}
            ],
        }
    ]
    return client


def _study(web: TestClient) -> dict:
    return web.app.state.ui_state.current_nested_items["studies"][0]


def test_a_form_two_levels_down_saves(web: TestClient) -> None:
    web.get("/nested/Investigation/studies/0")
    web.get("/nested/Study/observation_units/0")

    saved = web.post(
        "/nested/Study/observation_units/0",
        data={"unique_id": "OU-1", "observation_unit_type": "plant"},
    )

    assert saved.status_code == 200, saved.text[:200]
    study_form = web.app.state.ui_state.nested_edit_stack[0]
    unit = study_form.nested_items["observation_units"][0]
    assert unit["observation_unit_type"] == "plant"


def test_a_form_three_levels_down_saves(web: TestClient) -> None:
    web.get("/nested/Investigation/studies/0")
    web.get("/nested/Study/observation_units/0")
    web.get("/nested/ObservationUnit/samples/0")

    saved = web.post(
        "/nested/ObservationUnit/samples/0",
        data={"unique_id": "SAM-1", "plant_anatomical_entity": "leaf"},
    )

    assert saved.status_code == 200, saved.text[:200]
    unit_form = web.app.state.ui_state.nested_edit_stack[1]
    assert unit_form.nested_items["samples"][0]["plant_anatomical_entity"] == "leaf"


def test_save_and_back_two_levels_down_shows_the_studys_units(
    web: TestClient,
) -> None:
    web.get("/nested/Investigation/studies/0")
    web.get("/nested/Study/observation_units/0")

    back = web.post(
        "/nested/Study/observation_units/0",
        data={"unique_id": "OU-1", "_action": "back"},
    )

    assert back.status_code == 200, back.text[:200]
    assert "OU-1" in back.text
    assert len(web.app.state.ui_state.nested_edit_stack) == 1


def test_a_save_that_does_not_name_the_open_form_is_refused(web: TestClient) -> None:
    web.get("/nested/Investigation/studies/0")
    web.get("/nested/Study/observation_units/0")

    stale = web.post("/nested/Investigation/studies/0", data={"title": "changed"})

    assert stale.status_code == 404
    assert _study(web)["title"] == "S"


def test_the_save_route_does_not_resolve_its_row_like_opening() -> None:
    """Gate: the save reads the open form's own rows, never the shown form's children."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(nested)))
    save = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "save_nested_item"
    )
    called = {
        node.func.id
        for node in ast.walk(save)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "get_items_store" not in called
    assert "form_rows" in called
