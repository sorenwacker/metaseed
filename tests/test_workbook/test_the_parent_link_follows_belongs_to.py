"""An Excel import takes a row's parent from Belongs to, and its parent link with it (#879).

A workbook names a Study's Investigation twice: in **Belongs to** and in the
``investigation_id`` column. The import placed the row by the first and stored
the second as typed, so a Study moved in Excel to another Investigation kept
naming the old one.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from metaseed import MetaseedClient
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

PROFILE, VERSION = "miappe", "1.2"
NAME = "test-moved-study"


def _save_a_study_under_the_first_of_two_investigations() -> None:
    client = MetaseedClient(PROFILE, VERSION)
    first = client.create_entity(
        "Investigation", {"unique_id": "INV-1", "title": "First"}, skip_validation=True
    )
    client.create_entity(
        "Investigation", {"unique_id": "INV-2", "title": "Second"}, skip_validation=True
    )
    client.create_entity(
        "Study",
        {"unique_id": "STU-1", "title": "Field study", "investigation_id": "INV-1"},
        parent_id=first.id,
        skip_validation=True,
    )
    path = Path(os.environ["METASEED_DATASETS_DIR"]) / f"{NAME}.json"
    path.write_text(json.dumps({"name": NAME, **client.serialize()}))


def test_a_row_moved_to_another_parent_names_that_parent_and_the_import_says_so() -> (
    None
):
    _save_a_study_under_the_first_of_two_investigations()
    client = TestClient(create_app(AppState()))
    client.get(f"/dataset/{NAME}/edit")
    workbook = load_workbook(io.BytesIO(client.get("/export").content))
    sheet = workbook["Study"]
    headings = [cell.value for cell in sheet[1]]
    sheet.cell(row=2, column=headings.index("Belongs to") + 1, value="INV-2")
    edited = io.BytesIO()
    workbook.save(edited)

    response = client.post(
        f"/dataset/{NAME}/import",
        files={"file": (f"{NAME}.xlsx", edited.getvalue(), "application/octet-stream")},
    )

    (study,) = (
        e
        for e in FilesystemDatasetRepository().load(NAME).entities
        if e["_type"] == "Study"
    )
    assert study["investigation_id"] == "INV-2"
    assert (
        "Study STU-1: investigation_id INV-1 replaced by INV-2, the record that holds it"
        in response.text
    ), response.text
