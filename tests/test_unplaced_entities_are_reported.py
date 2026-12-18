"""An entity the profile cannot place is reported, never dropped quietly (#513).

The flat format dropped such an entity with a log warning only. Since #500,
``metaseed dataset import`` stores what loaded, so the drop reached the file
with only a lower "Wrote N entities" to show for it; and every save of a
partially loaded dataset wrote the truncation back over the file it came from.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from metaseed import MetaseedClient, SkippedNode
from metaseed.cli import app
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

PROFILE, VERSION = "miappe", "1.2"
_GOOD = {"_type": "Investigation", "unique_id": "INV-1", "title": "Kept"}
_UNKNOWN = {"_type": "NoSuchEntity", "unique_id": "X-1"}
_UNTYPED = {"unique_id": "X-2", "title": "No type"}


def _file(entities: list[dict], profile: str = PROFILE, version: str = VERSION) -> dict:
    return {"profile": profile, "version": version, "entities": entities}


def _write(name: str, entities: list[dict]) -> Path:
    path = Path(os.environ["METASEED_DATASETS_DIR"]) / f"{name}.json"
    path.write_text(json.dumps({"name": name, **_file(entities)}))
    return path


class TestTheFlatFormatReports:
    def test_an_unknown_type_is_reported_with_its_type(self) -> None:
        skipped: list[SkippedNode] = []

        loaded = MetaseedClient(PROFILE, VERSION).load(
            {"entities": [_GOOD, _UNKNOWN]}, on_skip=skipped.append
        )

        assert loaded == 1
        assert [(s.entity_type, s.node, s.descendants_dropped) for s in skipped] == [
            ("NoSuchEntity", _UNKNOWN, 0)
        ]
        assert "NoSuchEntity" in skipped[0].reason

    def test_an_entity_without_a_type_is_reported(self) -> None:
        skipped: list[SkippedNode] = []

        MetaseedClient(PROFILE, VERSION).load(
            {"entities": [_GOOD, _UNTYPED]}, on_skip=skipped.append
        )

        assert [(s.entity_type, s.node) for s in skipped] == [(None, _UNTYPED)]
        assert "_type" in skipped[0].reason

    def test_without_a_callback_the_load_still_drops_and_counts(self) -> None:
        assert (
            MetaseedClient(PROFILE, VERSION).load({"entities": [_GOOD, _UNKNOWN]}) == 1
        )


def test_a_dropped_entity_is_counted_beside_embedded_children() -> None:
    """The count was the file's length minus what loaded; the four children
    embedded in the Investigation load as entities of their own and hid it."""
    nested = {
        "_type": "Investigation",
        "identifier": "INV1",
        "title": "Nested",
        "studies": [
            {
                "identifier": "STU1",
                "title": "One",
                "assays": [{"identifier": "A1", "title": "A"}],
            },
            {"identifier": "STU2", "title": "Two"},
        ],
    }
    path = Path(os.environ["METASEED_DATASETS_DIR"]) / "test-masked-drop.json"
    path.write_text(
        json.dumps(
            {
                "name": "test-masked-drop",
                **_file([nested, _UNKNOWN], "seek-ready-template", "3.0"),
            }
        )
    )

    body = (
        TestClient(create_app(AppState()))
        .post("/api/datasets/load", json={"name": "test-masked-drop"})
        .json()
    )

    assert body["status"] == "partially_loaded"
    assert body["skipped_count"] == 1


class TestImportRefuses:
    def test_the_cli_import_names_the_type_and_stores_nothing(
        self, tmp_path: Path
    ) -> None:
        source = tmp_path / "unplaced.json"
        source.write_text(json.dumps(_file([_GOOD, _UNKNOWN])))

        result = CliRunner().invoke(
            app, ["dataset", "import", "test-unplaced", str(source)]
        )

        assert result.exit_code != 0
        assert "NoSuchEntity" in result.output
        assert not FilesystemDatasetRepository().exists("test-unplaced")

    def test_the_web_import_names_the_type_and_keeps_the_open_dataset(self) -> None:
        _write("test-open-before", [_GOOD])
        state = AppState()
        client = TestClient(create_app(state))
        client.post("/api/datasets/load", json={"name": "test-open-before"})

        response = client.post(
            "/import",
            files={
                "file": (
                    "unplaced.json",
                    json.dumps(_file([_UNKNOWN])),
                    "application/json",
                )
            },
        )

        assert "Import failed" in response.text
        assert "NoSuchEntity" in response.text
        entities = state.get_or_create_facade().list_entities()
        assert [e.instance.title for e in entities] == ["Kept"]


class TestAPartialLoadIsNotSaved:
    def test_the_web_save_is_refused_and_the_file_keeps_the_entity(self) -> None:
        path = _write("test-partial-save", [_GOOD, _UNKNOWN])
        client = TestClient(create_app(AppState()))
        client.post("/api/datasets/load", json={"name": "test-partial-save"})

        response = client.post("/api/datasets/save", json={"name": "test-partial-save"})

        assert response.status_code == 400
        assert "NoSuchEntity" in response.text
        stored = json.loads(path.read_text())["entities"]
        assert _UNKNOWN in stored

    def test_the_mcp_save_is_refused_and_the_file_keeps_the_entity(self) -> None:
        from metaseed.agent.mcp import server as srv
        from metaseed.agent.mcp.server import create_server
        from metaseed.session.dataset_manager import DatasetManagerFactory

        path = _write("test-partial-mcp", [_GOOD, _UNKNOWN])
        srv.set_mcp_state(AppState(profile=PROFILE, version=VERSION))
        srv.get_context().dataset_factory = DatasetManagerFactory(
            sync_repo=FilesystemDatasetRepository()
        )
        tools = create_server()._tool_manager._tools
        tools["load_dataset"].fn(name="test-partial-mcp")

        out = json.loads(tools["save_dataset"].fn(name="test-partial-mcp"))

        assert "NoSuchEntity" in out.get("error", "")
        assert _UNKNOWN in json.loads(path.read_text())["entities"]

    def test_a_whole_load_saves(self) -> None:
        _write("test-whole-save", [_GOOD])
        client = TestClient(create_app(AppState()))
        client.post("/api/datasets/load", json={"name": "test-whole-save"})

        response = client.post("/api/datasets/save", json={"name": "test-whole-save"})

        assert response.status_code == 200
        assert response.json()["status"] == "saved"


def test_checking_a_stored_file_reports_what_it_cannot_place(tmp_path: Path) -> None:
    """``metaseed check`` validated what loaded and said "passed" for a file
    whose other entities the profile could not place."""
    client = MetaseedClient(PROFILE, VERSION)
    client.load_nested(
        {
            "unique_id": "INV001",
            "title": "Test Investigation",
            "description": "A test",
            "contacts": [{"investigation_id": "INV001", "name": "Test Person"}],
            "studies": [
                {
                    "unique_id": "STU001",
                    "investigation_id": "INV001",
                    "title": "Test Study",
                }
            ],
        }
    )
    assert client.validate().valid
    entities = [*client.serialize()["entities"], _UNKNOWN]
    path = tmp_path / "stored.json"
    path.write_text(json.dumps({"name": "test-check", **_file(entities)}))

    result = CliRunner().invoke(app, ["check", str(path)])

    assert result.exit_code != 0
    assert "NoSuchEntity" in result.output


def test_the_dataset_page_names_the_entities_and_says_changes_are_not_saved() -> None:
    _write("test-partial-warning", [_GOOD, _UNKNOWN])

    page = (
        TestClient(create_app(AppState()))
        .get("/dataset/test-partial-warning/edit")
        .text
    )

    assert "NoSuchEntity" in page
    assert "changes to this dataset are not saved" in page
