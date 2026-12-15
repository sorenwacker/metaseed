"""An imported file is saved: over the open dataset from its toolbar, as a new one from the list.

The toolbar and the dataset list both posted the file to ``/import``, which
replaced the session's records without saving them and kept the open dataset's
name. The next graph or validation poll reloaded the open dataset from disk and
the import was gone; an edit before the poll saved the import over the open
dataset instead. Either way the page had said "Imported N entities".
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.ui.app import create_app
from metaseed.ui.state import AppState

PROFILE, VERSION = "miappe", "1.2"
_KEPT = {"_type": "Investigation", "unique_id": "INV-1", "title": "Kept"}
_IMPORTED = {"_type": "Investigation", "unique_id": "INV-2", "title": "Imported"}


def _write(name: str, entities: list[dict]) -> None:
    path = Path(os.environ["METASEED_DATASETS_DIR"]) / f"{name}.json"
    path.write_text(
        json.dumps(
            {"name": name, "profile": PROFILE, "version": VERSION, "entities": entities}
        )
    )


def _stored_titles(name: str) -> list[str]:
    data = FilesystemDatasetRepository().load(name)
    return [e.get("title") for e in data.entities if e.get("_type") == "Investigation"]


def _file(entities: list[dict], profile: str = PROFILE, version: str = VERSION) -> str:
    return json.dumps({"profile": profile, "version": version, "entities": entities})


def _open(name: str) -> tuple[AppState, TestClient]:
    _write(name, [_KEPT])
    state = AppState()
    client = TestClient(create_app(state))
    client.get(f"/dataset/{name}/edit")
    assert state._current_dataset == name
    return state, client


def _session_titles(state: AppState) -> list[str]:
    return [e.instance.title for e in state.get_or_create_facade().list_entities()]


class TestTheToolbarImportReplacesTheOpenDataset:
    def test_the_file_replaces_the_records_and_is_saved(self) -> None:
        state, client = _open("test-open")

        response = client.post(
            "/dataset/test-open/import",
            files={"file": ("data.json", _file([_IMPORTED]), "application/json")},
        )

        assert "notification-success" in response.text, response.text
        assert response.headers.get("HX-Trigger") == "refreshPage"
        assert _stored_titles("test-open") == ["Imported"]
        assert state._current_dataset == "test-open"
        assert _session_titles(state) == ["Imported"]

    def test_an_edited_workbook_round_trips_into_the_dataset(self) -> None:
        _state, client = _open("test-round-trip")
        workbook = load_workbook(io.BytesIO(client.get("/export").content))
        sheet = workbook["Investigation"]
        headings = [cell.value for cell in sheet[1]]
        sheet.cell(row=2, column=headings.index("title") + 1, value="Edited in Excel")
        edited = io.BytesIO()
        workbook.save(edited)

        response = client.post(
            "/dataset/test-round-trip/import",
            files={
                "file": (
                    "test-round-trip.xlsx",
                    edited.getvalue(),
                    "application/octet-stream",
                )
            },
        )

        assert "notification-success" in response.text, response.text
        assert _stored_titles("test-round-trip") == ["Edited in Excel"]

    def test_a_file_of_another_profile_is_refused_and_nothing_changes(self) -> None:
        state, client = _open("test-other-profile")
        isa = [{"_type": "Investigation", "identifier": "I-1", "title": "ISA"}]

        response = client.post(
            "/dataset/test-other-profile/import",
            files={"file": ("isa.json", _file(isa, "isa", "1.0"), "application/json")},
        )

        assert "notification-error" in response.text
        assert "isa 1.0" in response.text and "miappe 1.2" in response.text
        assert _stored_titles("test-other-profile") == ["Kept"]
        assert (state.profile, _session_titles(state)) == ("miappe", ["Kept"])

    def test_a_file_that_cannot_be_imported_changes_nothing(self) -> None:
        state, client = _open("test-bad-file")

        response = client.post(
            "/dataset/test-bad-file/import",
            files={"file": ("bad.json", "{nope", "application/json")},
        )

        assert "Import failed: Invalid JSON" in response.text
        assert _stored_titles("test-bad-file") == ["Kept"]
        assert _session_titles(state) == ["Kept"]

    def test_a_dataset_that_is_not_open_is_not_written(self) -> None:
        """A page left open on another dataset must not import into the wrong one."""
        _write("test-not-open", [_KEPT])
        _state, client = _open("test-open-instead")

        response = client.post(
            "/dataset/test-not-open/import",
            files={"file": ("data.json", _file([_IMPORTED]), "application/json")},
        )

        assert response.status_code == 409
        assert _stored_titles("test-not-open") == ["Kept"]
        assert _stored_titles("test-open-instead") == ["Kept"]


class TestTheListImportAddsADataset:
    def test_a_dataset_file_becomes_a_new_dataset_named_after_it(self) -> None:
        state, client = _open("test-already-open")

        response = client.post(
            "/import",
            files={
                "file": ("test-imported.json", _file([_IMPORTED]), "application/json")
            },
        )

        assert response.headers.get("HX-Redirect") == "/dataset/test-imported/edit"
        assert _stored_titles("test-imported") == ["Imported"]
        assert _stored_titles("test-already-open") == ["Kept"]
        assert state._current_dataset == "test-imported"

    def test_a_taken_name_gets_a_number(self) -> None:
        _write("test-taken", [_KEPT])
        client = TestClient(create_app(AppState()))

        response = client.post(
            "/import",
            files={"file": ("test-taken.json", _file([_IMPORTED]), "application/json")},
        )

        assert response.headers.get("HX-Redirect") == "/dataset/test-taken-2/edit"
        assert _stored_titles("test-taken") == ["Kept"]
        assert _stored_titles("test-taken-2") == ["Imported"]

    def test_a_workbook_is_refused_because_it_does_not_name_its_profile(self) -> None:
        state, client = _open("test-workbook-source")
        workbook = client.get("/export").content

        response = client.post(
            "/import",
            files={"file": ("test-wb.xlsx", workbook, "application/octet-stream")},
        )

        assert "notification-error" in response.text
        assert "does not record its profile" in response.text
        assert not FilesystemDatasetRepository().exists("test-wb")
        assert state._current_dataset == "test-workbook-source"
