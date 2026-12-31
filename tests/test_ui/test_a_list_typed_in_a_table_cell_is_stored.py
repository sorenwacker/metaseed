"""A list field typed in a table cell is stored as its list (261231).

Walking the SEEK tutorial, two Sample rows with *Input* typed in the Study's
Samples table were refused on **Save** with "Input should be a valid list": the
table stored the cell's text, and no text typed into the cell could be saved.
A cell holds a list's values separated by commas, as a workbook cell does
(docs/specification/system-specification.md, *Saving rows in the web
interface*).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed import MetaseedClient
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

DATASET = "test-list-cells"

SPEC = {
    "version": "1.0",
    "name": "list-cell-probe",
    "root_entity": "Study",
    "entities": {
        "Study": {
            "fields": [
                {"name": "title", "type": "string", "required": True},
                {"name": "samples", "type": "list", "items": "Sample"},
            ]
        },
        "Sample": {
            "fields": [
                {"name": "sample_name", "type": "string", "is_identifier": True},
                {"name": "Input", "type": "list", "items": "string", "required": True},
            ]
        },
    },
}


def _study_with_a_sample(inputs: str) -> tuple[TestClient, str, str]:
    """A study whose Samples table holds one row, typed as in the browser."""
    state = AppState()
    state.open_dataset(
        "list-cell-probe", "1.0", client=MetaseedClient.from_spec(SPEC), name=DATASET
    )
    study = state.add_node("Study", {"title": "Greenhouse pot trial"})
    http = TestClient(create_app(state), base_url="http://127.0.0.1")
    http.get(f"/form/Study/{study.id}")
    http.post("/table/Study/samples/row")
    for column, value in (("sample_name", "leaf-01"), ("Input", inputs)):
        http.post("/table/Study/samples/row/0/cell", data={column: value})
    saved = http.put(f"/entity/{study.id}", data={"title": "Greenhouse pot trial"})
    assert saved.status_code == 200, saved.text
    return http, study.id, saved.text


def _stored_samples() -> list[dict]:
    folder = Path(os.environ["METASEED_DATASETS_DIR"])
    (path,) = folder.rglob(f"{DATASET}.json")
    entities = json.loads(path.read_text())["entities"]
    return [e for e in entities if e["_type"] == "Sample"]


def test_the_cell_is_stored_as_the_list_of_its_values() -> None:
    _, _, page = _study_with_a_sample("plant-01, plant-02")

    assert "Not saved" not in page, page
    assert [s["Input"] for s in _stored_samples()] == [["plant-01", "plant-02"]]


def test_the_table_shows_the_stored_list_and_saves_it_unchanged() -> None:
    http, study_id, _ = _study_with_a_sample("plant-01")

    table = http.get(f"/form/Study/{study_id}").text
    again = http.put(f"/entity/{study_id}", data={"title": "Greenhouse pot trial"})

    assert 'value="plant-01"' in table
    assert "Not saved" not in again.text, again.text
    assert [s["Input"] for s in _stored_samples()] == [["plant-01"]]
