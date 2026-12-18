"""A row added inside a nested row is stored, or the save says it was not (#844).

A Study row saved with an ObservationUnit row inside it was refused by the Study
model: the unit row still held the blank cells a new row starts with. The form
answered "Saved" all the same, and the unit was never stored.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from metaseed.ui.app import create_app

STUDY = {
    "unique_id": "test-study-1",
    "investigation_id": "INV-2024-WHEAT-001",
    "title": "T",
}


@pytest.fixture
def study_form() -> tuple[TestClient, object]:
    """The MIAPPE 1.2 example open, with a new Study row saved in its own form."""
    app = create_app()
    client = TestClient(
        app,
        base_url="http://localhost",
        headers={"Origin": "http://localhost", "HX-Request": "true"},
    )
    client.post("/load-example/miappe/1.2", follow_redirects=True)
    page = client.get("/dataset/miappe-1_2-example/edit").text
    investigation = re.search(r"/form/Investigation/([0-9a-f]+)", page)[1]
    client.get(f"/form/Investigation/{investigation}")
    client.post("/table/Investigation/studies/row")
    rows = app.state.ui_state.current_nested_items["studies"]
    client.get(f"/nested/Investigation/studies/{len(rows) - 1}")
    assert (
        "Saved"
        in client.post(
            f"/nested/Investigation/studies/{len(rows) - 1}", data=STUDY
        ).text
    )
    return client, app.state.ui_state


def _save_unit(client: TestClient, unit: dict[str, str]) -> str:
    """Add a unit row in the open Study form, save it, and save the Study again."""
    state = client.app.state.ui_state
    study_idx = state.nested_edit_stack[-1].row_idx
    client.post("/table/Study/observation_units/row")
    client.get("/nested/Study/observation_units/0")
    client.post("/nested/Study/observation_units/0", data={**unit, "_action": "back"})
    client.get(f"/nested/Investigation/studies/{study_idx}?resume=true")
    return client.post(f"/nested/Investigation/studies/{study_idx}", data=STUDY).text


def _records(state, entity_type: str) -> dict[str, object]:
    return {
        node.instance.unique_id: node
        for node in state.nodes_by_id.values()
        if node.entity_type == entity_type
    }


def _dataset_file() -> dict:
    (path,) = Path(os.environ["METASEED_DATASETS_DIR"]).glob("miappe-1_2-example.json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_unit_saved_in_a_study_row_is_a_record_under_the_study(study_form) -> None:
    client, state = study_form

    answer = _save_unit(
        client, {"unique_id": "test-unit-1", "study_id": "test-study-1"}
    )

    assert "Saved" in answer and "Not saved" not in answer
    unit = _records(state, "ObservationUnit")["test-unit-1"]
    assert unit.parent_id == _records(state, "Study")["test-study-1"].id
    assert "test-unit-1" in json.dumps(_dataset_file())


def test_a_unit_the_model_refuses_is_reported_not_saved(study_form) -> None:
    client, state = study_form

    answer = _save_unit(
        client,
        {
            "unique_id": "test-unit-2",
            "study_id": "test-study-1",
            "observation_unit_type": "test-not-a-unit-type",
        },
    )

    assert "Not saved" in answer
    assert "test-unit-2" not in _records(state, "ObservationUnit")


def test_saving_a_record_s_rows_keeps_the_copies_a_row_holds() -> None:
    """The open record's rows are stored one level deep, as before #844.

    The REMBI example's Annotation holds copies of its authors and file
    metadata in its own data. Saving the record the Annotation belongs to
    stores the Annotation row; storing the copies inside it as rows of their
    own dropped them from the file. Only the rows typed into a nested form are
    stored at every depth.
    """
    from metaseed.examples import read_example
    from metaseed.session.nested_items import get_nested_items_for_edit
    from metaseed.session.state import AppState
    from metaseed.ui.helpers.validation import materialize_nested_children

    example = read_example("rembi", "1.5")
    state = AppState(profile="rembi", version="1.5")
    facade = state.get_or_create_facade()
    facade.load_nested(example.document, example.root_entity)
    (annotation,) = [
        n
        for n in state.nodes_by_id.values()
        if n.entity_type == "Annotation" and n.instance.model_dump().get("authors")
    ]
    held = annotation.instance.model_dump(exclude_none=True)
    parent = state.nodes_by_id[annotation.parent_id]
    state.editing_node_id = parent.id
    state.current_nested_items = get_nested_items_for_edit(
        parent, facade.get_helper(parent.entity_type), facade
    )

    result = materialize_nested_children(
        state, facade, parent.id, parent.entity_type, None
    )

    assert result.errors == []
    stored = state.nodes_by_id[annotation.id].instance.model_dump(exclude_none=True)
    assert stored["authors"] == held["authors"]
    assert stored["file_metadata"] == held["file_metadata"]
    assert [n for n in state.nodes_by_id.values() if n.parent_id == annotation.id] == []


def test_a_row_inside_a_row_is_read_like_the_row() -> None:
    """Blank cells and bookkeeping keys go at every depth; a blank inner row goes."""
    from metaseed.forms import row_values

    row = {
        "_idx": 0,
        "unique_id": "test-study-1",
        "title": "",
        "observation_units": [
            {
                "_idx": 0,
                "unique_id": "test-unit-1",
                "entry_type": "",
                "external_references": "",
            },
            {"_idx": 1, "unique_id": "", "entry_type": None},
        ],
        "contact": {"_idx": 0, "name": "test-contact", "email": ""},
        "keywords": ["test-a", ""],
    }

    assert row_values(row) == {
        "unique_id": "test-study-1",
        "observation_units": [{"unique_id": "test-unit-1"}],
        "contact": {"name": "test-contact"},
        "keywords": ["test-a", ""],
    }
