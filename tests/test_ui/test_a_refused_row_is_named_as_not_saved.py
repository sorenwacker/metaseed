"""A row its field checks refuse is named as not saved (261231).

A row of a record's table that the model refuses is kept in its table and not
stored (docs/specification/system-specification.md, *Saving rows in the web
interface*). The record's **Save** listed it with the record's own gaps, as
"Saved draft Survey: North field (incomplete — Sample: Input should be
greater than or equal to 0)": it read as saved, and named neither the sample
nor the field. A person who closed the app then lost the row.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed import MetaseedClient
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

DATASET = "test-draft-rows"

SPEC = {
    "version": "1.0",
    "name": "draft-row-probe",
    "root_entity": "Survey",
    "entities": {
        "Survey": {
            "fields": [
                {"name": "title", "type": "string", "required": True},
                {"name": "samples", "type": "list", "items": "Sample"},
            ]
        },
        "Sample": {
            "fields": [
                {"name": "sample_id", "type": "string", "is_identifier": True},
                {
                    "name": "depth_cm",
                    "type": "integer",
                    "constraints": {"minimum": 0},
                },
            ]
        },
    },
}


def _survey_with_a_row(depth: str) -> tuple[TestClient, AppState, str, str]:
    """A survey whose Samples table holds one row, typed as in the browser."""
    state = AppState()
    state.open_dataset(
        "draft-row-probe", "1.0", client=MetaseedClient.from_spec(SPEC), name=DATASET
    )
    survey = state.add_node("Survey", {"title": "North field"})
    http = TestClient(create_app(state), base_url="http://127.0.0.1")
    http.get(f"/form/Survey/{survey.id}")
    http.post("/table/Survey/samples/row")
    for column, value in (("sample_id", "S1"), ("depth_cm", depth)):
        http.post("/table/Survey/samples/row/0/cell", data={column: value})
    saved = http.put(f"/entity/{survey.id}", data={"title": "North field"})
    assert saved.status_code == 200, saved.text
    return http, state, survey.id, saved.text


def _written() -> str:
    folder = Path(os.environ["METASEED_DATASETS_DIR"])
    return "\n".join(p.read_text() for p in folder.rglob(f"{DATASET}*") if p.is_file())


def test_the_save_says_which_row_was_not_saved_and_why() -> None:
    _, _, _, page = _survey_with_a_row("-5")

    assert (
        "Not saved: Sample S1: Depth cm: Input should be greater than or equal to 0"
        in page
    ), page


def test_the_refused_row_stays_in_its_table_and_out_of_the_file() -> None:
    _, state, _, _ = _survey_with_a_row("-5")

    rows = state.current_nested_items["samples"]
    assert [row.get("sample_id") for row in rows] == ["S1"]
    assert "S1" not in _written()
