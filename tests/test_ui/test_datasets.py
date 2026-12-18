"""Tests for dataset persistence."""

import json

import pytest

from metaseed.repositories.dataset_repository import DatasetRepository
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.dataset_manager import DatasetManager, DatasetManagerFactory
from metaseed.session.datasets import validate_dataset_name
from metaseed.session.state import AppState


@pytest.fixture
def factory(temp_datasets_dir) -> DatasetManagerFactory:
    """A factory over ``temp_datasets_dir``, as a host composes one."""
    return DatasetManagerFactory(FilesystemDatasetRepository(temp_datasets_dir))


def _manager(
    factory: DatasetManagerFactory, state: AppState | None = None
) -> DatasetManager:
    return factory.get_manager(state or AppState())


class TestValidateDatasetName:
    """Tests for dataset name validation."""

    def test_valid_names(self):
        """Valid names should pass."""
        assert validate_dataset_name("my-dataset") is None
        assert validate_dataset_name("dataset_123") is None
        assert validate_dataset_name("MyDataset") is None
        assert validate_dataset_name("a") is None

    def test_empty_name(self):
        """Empty name should fail."""
        assert validate_dataset_name("") is not None
        assert DatasetRepository.validate_name("   ") is not None

    def test_invalid_start_char(self):
        """Name starting with invalid char should fail."""
        assert validate_dataset_name("-dataset") is not None
        assert validate_dataset_name("_dataset") is not None
        # Numbers at start are allowed
        assert validate_dataset_name("123dataset") is None

    def test_invalid_chars(self):
        """Name with invalid chars should fail."""
        assert validate_dataset_name("my dataset") is not None
        assert validate_dataset_name("my.dataset") is not None
        assert validate_dataset_name("my/dataset") is not None

    def test_too_long(self):
        """Name over 64 chars should fail."""
        assert validate_dataset_name("a" * 65) is not None
        assert validate_dataset_name("a" * 64) is None


class TestListDatasets:
    """Tests for listing datasets."""

    def test_empty_directory(self, factory):
        """Empty directory should return empty list."""
        assert _manager(factory).list_datasets() == []

    def test_lists_datasets(self, temp_datasets_dir, factory):
        """Should list saved datasets."""
        # Create test dataset files
        (temp_datasets_dir / "test1.json").write_text(
            json.dumps(
                {
                    "name": "test1",
                    "profile": "miappe",
                    "version": "1.2",
                    "entities": [{"_type": "Investigation"}],
                    "modified": "2024-01-01T00:00:00",
                }
            )
        )
        (temp_datasets_dir / "test2.json").write_text(
            json.dumps(
                {
                    "name": "test2",
                    "profile": "isa",
                    "version": "1.0",
                    "entities": [],
                    "modified": "2024-01-02T00:00:00",
                }
            )
        )

        result = _manager(factory).list_datasets()
        assert len(result) == 2

        names = [d.name for d in result]
        assert "test1" in names
        assert "test2" in names

    def test_skips_invalid_files(self, temp_datasets_dir, factory):
        """Should skip invalid JSON files."""
        (temp_datasets_dir / "valid.json").write_text(
            json.dumps(
                {"name": "valid", "profile": "miappe", "version": "1.0", "entities": []}
            )
        )
        (temp_datasets_dir / "invalid.json").write_text("not json")

        result = _manager(factory).list_datasets()
        assert [d.name for d in result] == ["valid"]


class TestSaveDataset:
    """Tests for saving datasets."""

    def test_save_empty_state(self, temp_datasets_dir, factory):
        """Should save empty state."""
        state = AppState(profile="miappe")

        result = _manager(factory, state).save_dataset("test-dataset")

        assert (result.name, result.profile, result.entity_count) == (
            "test-dataset",
            "miappe",
            0,
        )

        # Verify file was created
        path = temp_datasets_dir / "test-dataset.json"
        assert path.exists()

    def test_save_with_entities(self, temp_datasets_dir, factory):
        """Should save state with entities."""
        state = AppState(profile="miappe")
        facade = state.get_or_create_facade()

        # Create an investigation
        inv = facade.Investigation.create(
            unique_id="INV-001",
            title="Test Investigation",
        )
        state.add_node("Investigation", inv)

        result = _manager(factory, state).save_dataset("test-with-entities")

        assert result.entity_count == 1

        # Verify content
        path = temp_datasets_dir / "test-with-entities.json"
        data = json.loads(path.read_text())
        assert len(data["entities"]) == 1
        assert data["entities"][0]["_type"] == "Investigation"
        assert data["entities"][0]["unique_id"] == "INV-001"

    def test_save_invalid_name(self, factory):
        """Should reject invalid names."""
        manager = _manager(factory, AppState(profile="miappe"))

        with pytest.raises(ValueError, match=r"Dataset name is required"):
            manager.save_dataset("")

        with pytest.raises(ValueError, match=r"Name must start with alphanumeric"):
            manager.save_dataset("invalid name")


class TestLoadDataset:
    """Tests for loading datasets."""

    def test_load_dataset(self, temp_datasets_dir, factory):
        """Should load dataset into state."""
        # Create dataset file
        (temp_datasets_dir / "mydata.json").write_text(
            json.dumps(
                {
                    "name": "mydata",
                    "profile": "miappe",
                    "version": "1.2",
                    "entities": [
                        {
                            "_type": "Investigation",
                            "unique_id": "INV-001",
                            "title": "Test Investigation",
                        }
                    ],
                }
            )
        )

        state = AppState(profile="isa")  # Different initial profile
        result = _manager(factory, state).load_dataset("mydata")

        assert (result.name, result.entity_count) == ("mydata", 1)
        assert state.profile == "miappe"
        assert len(state.entity_tree) == 1

    def test_load_nonexistent(self, factory):
        """Should raise error for nonexistent dataset."""
        with pytest.raises(FileNotFoundError):
            _manager(factory).load_dataset("nonexistent")


class TestDeleteDataset:
    """Tests for deleting datasets."""

    def test_delete_existing(self, temp_datasets_dir, factory):
        """Should delete existing dataset."""
        path = temp_datasets_dir / "todelete.json"
        path.write_text(json.dumps({"name": "todelete"}))

        assert _manager(factory).delete_dataset("todelete") is True
        assert not path.exists()

    def test_delete_nonexistent(self, factory):
        """Should return False for nonexistent."""
        assert _manager(factory).delete_dataset("nonexistent") is False
