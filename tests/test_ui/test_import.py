"""Tests for dataset JSON import (helper and /import route)."""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.ui.app import create_app
from metaseed.ui.datasets import import_payload, read_dataset_file
from metaseed.ui.state import AppState


@pytest.fixture
def temp_datasets_dir(tmp_path):
    """Use a temporary directory for datasets so tests never touch real storage."""
    from metaseed.ui.datasets import _factory_var

    datasets_dir = tmp_path / "datasets"
    datasets_dir.mkdir()

    token = _factory_var.set(None)
    try:
        with (
            patch(
                "metaseed.repositories.filesystem_dataset.DEFAULT_DATASETS_DIR",
                datasets_dir,
            ),
        ):
            yield datasets_dir
    finally:
        _factory_var.reset(token)


def _dataset_json(profile: str = "miappe", version: str = "1.2") -> str:
    """Build a minimal valid dataset JSON document."""
    return json.dumps(
        {
            "name": "imported",
            "profile": profile,
            "version": version,
            "entities": [
                {
                    "_type": "Investigation",
                    "unique_id": "INV-001",
                    "title": "Imported Investigation",
                }
            ],
        }
    )


def import_dataset(state: AppState, raw: bytes | str) -> dict:
    """What both Import routes do with a dataset file before saving it."""
    return import_payload(state, read_dataset_file(raw))


class TestImportDatasetHelper:
    """Tests for reading and installing a dataset file."""

    def test_imports_entities_and_switches_profile(self, temp_datasets_dir):
        """A valid dataset JSON loads its entities and adopts its profile."""
        state = AppState(profile="isa")  # different starting profile

        result = import_dataset(state, _dataset_json())

        assert result["profile"] == "miappe"
        assert result["entity_count"] == 1
        assert state.profile == "miappe"
        assert len(state.entity_tree) == 1
        assert state.entity_tree[0].entity_type == "Investigation"

    def test_accepts_bytes(self, temp_datasets_dir):
        """Raw bytes (as delivered by an upload) are accepted."""
        state = AppState(profile="miappe")

        result = import_dataset(state, _dataset_json().encode("utf-8"))

        assert result["entity_count"] == 1

    def test_roundtrip_with_saved_format(self, temp_datasets_dir):
        """Importing the exact output of facade.to_dict() restores the entities."""
        source = AppState(profile="miappe")
        facade = source.get_or_create_facade()
        facade.add_entity("Investigation", {"unique_id": "INV-9", "title": "Roundtrip"})
        payload = json.dumps(
            {"profile": "miappe", "version": "1.2", "entities": facade.to_dict()}
        )

        target = AppState(profile="isa")
        result = import_dataset(target, payload)

        assert result["entity_count"] == 1
        assert target.entity_tree[0].instance.unique_id == "INV-9"

    def test_invalid_json_raises(self, temp_datasets_dir):
        """Non-JSON content raises ValueError, not a JSON decode error."""
        state = AppState(profile="miappe")

        with pytest.raises(ValueError, match="Invalid JSON"):
            import_dataset(state, "{not valid json")

    def test_missing_required_keys_raises(self, temp_datasets_dir):
        """A document without profile/entities is rejected."""
        state = AppState(profile="miappe")

        with pytest.raises(ValueError, match=r"profile.*entities"):
            import_dataset(state, json.dumps({"name": "x"}))

    def test_entities_must_be_list(self, temp_datasets_dir):
        """entities given as a non-list is rejected."""
        state = AppState(profile="miappe")

        with pytest.raises(ValueError, match="must be a list"):
            import_dataset(state, json.dumps({"profile": "miappe", "entities": {}}))

    def test_non_object_payload_raises(self, temp_datasets_dir):
        """A top-level JSON array is rejected."""
        state = AppState(profile="miappe")

        with pytest.raises(ValueError, match="must be an object"):
            import_dataset(state, json.dumps([1, 2, 3]))


class TestImportRoute:
    """Tests for the POST /import route."""

    def test_import_route_saves_a_new_dataset(self, temp_datasets_dir):
        """Uploading a valid file saves it as a dataset named after the file."""
        state = AppState()
        client = TestClient(create_app(state))

        response = client.post(
            "/import",
            files={"file": ("test-data.json", _dataset_json(), "application/json")},
        )

        assert "Imported as dataset test-data" in response.text
        assert response.headers["HX-Redirect"] == "/dataset/test-data/edit"
        stored = FilesystemDatasetRepository().load("test-data")
        assert [e["unique_id"] for e in stored.entities] == ["INV-001"]
        assert len(state.entity_tree) == 1

    def test_import_route_reports_invalid_file(self, temp_datasets_dir):
        """An invalid upload yields an error notification, not a 500."""
        state = AppState()
        client = TestClient(create_app(state))

        response = client.post(
            "/import",
            files={"file": ("bad.json", "{nope", "application/json")},
        )

        assert response.status_code == 200
        assert "Import failed" in response.text
        assert "notification-error" in response.text


def test_import_keeps_created_and_catalog_metadata(temp_datasets_dir):
    """A saved dataset file's creation time and catalog card survive an import."""
    state = AppState()
    saved = {
        "name": "test-with-card",
        "profile": "miappe",
        "version": "1.1",
        "entities": [],
        "modified": "2026-10-01T10:00:00+00:00",
        "created": "2026-09-01T10:00:00+00:00",
        "catalog_metadata": {
            "title": "Example catalog title",
            "publisher": "Example Institute",
            "keywords": ["example"],
        },
    }

    info = import_dataset(state, json.dumps(saved))

    assert info["created"] == "2026-09-01T10:00:00+00:00"
    assert state.catalog_metadata is not None
    assert state.catalog_metadata.title == "Example catalog title"
    assert state.catalog_metadata.publisher == "Example Institute"
    assert state.catalog_metadata.keywords == ["example"]
