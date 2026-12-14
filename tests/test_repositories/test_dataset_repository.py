"""Tests for DatasetRepository and FilesystemDatasetRepository."""

import pytest

from metaseed.repositories.dataset_repository import (
    DatasetData,
    DatasetInfo,
    DatasetRepository,
)
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository


class TestDatasetRepository:
    """Tests for DatasetRepository ABC."""

    def test_validate_name_valid(self):
        """Valid names should pass validation."""
        assert DatasetRepository.validate_name("my-dataset") is None
        assert DatasetRepository.validate_name("dataset_123") is None
        assert DatasetRepository.validate_name("MyDataset") is None
        assert DatasetRepository.validate_name("a") is None
        assert DatasetRepository.validate_name("123dataset") is None

    def test_validate_name_empty(self):
        """Empty names should fail validation."""
        assert DatasetRepository.validate_name("") is not None

    def test_validate_name_invalid_start(self):
        """Names starting with invalid chars should fail."""
        assert DatasetRepository.validate_name("-dataset") is not None
        assert DatasetRepository.validate_name("_dataset") is not None

    def test_validate_name_invalid_chars(self):
        """Names with invalid chars should fail."""
        assert DatasetRepository.validate_name("my dataset") is not None
        assert DatasetRepository.validate_name("my.dataset") is not None
        assert DatasetRepository.validate_name("my/dataset") is not None

    def test_validate_name_too_long(self):
        """Names over 64 chars should fail."""
        assert DatasetRepository.validate_name("a" * 65) is not None
        assert DatasetRepository.validate_name("a" * 64) is None


class TestDatasetInfo:
    """Tests for DatasetInfo dataclass."""

    def test_create(self):
        """Should create DatasetInfo with all fields."""
        info = DatasetInfo(
            name="test-basic",
            profile="miappe",
            version="1.2",
            entity_count=5,
            modified="2024-01-01T00:00:00",
        )
        assert info.name == "test-basic"
        assert info.profile == "miappe"
        assert info.version == "1.2"
        assert info.entity_count == 5
        assert info.modified == "2024-01-01T00:00:00"


class TestDatasetData:
    """Tests for DatasetData dataclass."""

    def test_create_with_defaults(self):
        """Should create DatasetData with default values."""
        data = DatasetData(
            name="test-basic",
            profile="miappe",
            version="1.2",
        )
        assert data.name == "test-basic"
        assert data.entities == []
        assert data.modified == ""

    def test_create_with_entities(self):
        """Should create DatasetData with entities."""
        entities = [{"_type": "Investigation", "title": "Test"}]
        data = DatasetData(
            name="test-basic",
            profile="miappe",
            version="1.2",
            entities=entities,
            modified="2024-01-01T00:00:00",
        )
        assert len(data.entities) == 1
        assert data.entities[0]["_type"] == "Investigation"


class TestFilesystemDatasetRepository:
    """Tests for FilesystemDatasetRepository."""

    @pytest.fixture
    def repo(self, tmp_path):
        """Create repository with temp directory."""
        datasets_dir = tmp_path / "datasets"
        datasets_dir.mkdir()
        return FilesystemDatasetRepository(datasets_dir)

    def test_list_empty(self, repo):
        """Empty directory should return empty list."""
        result = repo.list()
        assert result == []

    def test_save_and_load(self, repo):
        """Should save and load dataset."""
        data = DatasetData(
            name="test-basic",
            profile="miappe",
            version="1.2",
            entities=[{"_type": "Investigation", "unique_id": "INV-001"}],
            modified="2024-01-01T00:00:00",
        )

        info = repo.save("test-basic", data)
        assert info.name == "test-basic"
        assert info.profile == "miappe"
        assert info.entity_count == 1

        loaded = repo.load("test-basic")
        assert loaded.name == "test-basic"
        assert loaded.profile == "miappe"
        assert len(loaded.entities) == 1
        assert loaded.entities[0]["unique_id"] == "INV-001"

    def test_save_invalid_name(self, repo):
        """Should reject invalid names."""
        data = DatasetData(name="", profile="miappe", version="1.2")
        with pytest.raises(ValueError, match=r"Dataset name is required"):
            repo.save("", data)

    def test_load_nonexistent(self, repo):
        """Should raise FileNotFoundError for nonexistent."""
        with pytest.raises(FileNotFoundError):
            repo.load("nonexistent")

    def test_delete(self, repo):
        """Should delete existing dataset."""
        data = DatasetData(name="test-to-delete", profile="miappe", version="1.2")
        repo.save("test-to-delete", data)

        assert repo.exists("test-to-delete")
        assert repo.delete("test-to-delete") is True
        assert not repo.exists("test-to-delete")

    def test_delete_nonexistent(self, repo):
        """Should return False for nonexistent."""
        assert repo.delete("nonexistent") is False

    @pytest.mark.parametrize(
        "evil_name",
        [
            "../secret",
            "../../etc/passwd",
            "sub/../../escape",
            "/etc/passwd",
            "..",
        ],
    )
    def test_load_rejects_path_traversal(self, repo, tmp_path, evil_name):
        """load() must not read files outside the datasets directory.

        The name becomes a filename, so an unvalidated ``../secret`` (or an
        absolute path) would escape the datasets dir. Every read/delete path,
        not only save, must reject such names.
        """
        outside = tmp_path / "secret.json"
        outside.write_text('{"name": "secret", "profile": "x", "version": "1"}')

        with pytest.raises(ValueError, match=r"Name must start with alphanumeric"):
            repo.load(evil_name)

    def test_a_path_outside_the_directory_is_refused_even_past_the_name_check(
        self, repo, monkeypatch
    ):
        """The resolved path must stay in the datasets directory whatever the
        name check lets through: the second line of defence, and the guard
        the code scanner can see (#624)."""
        monkeypatch.setattr(repo, "validate_name", lambda _name: None)

        with pytest.raises(ValueError, match=r"Invalid dataset name"):
            repo.load("../escape")

    def test_delete_rejects_path_traversal(self, repo, tmp_path):
        """delete() must not unlink files outside the datasets directory."""
        victim = tmp_path / "victim.json"
        victim.write_text("{}")

        with pytest.raises(ValueError, match=r"Name must start with alphanumeric"):
            repo.delete("../victim")
        assert victim.exists()  # untouched

    def test_exists_rejects_path_traversal(self, repo, tmp_path):
        """exists() must not probe files outside the datasets directory."""
        outside = tmp_path / "probe.json"
        outside.write_text("{}")

        with pytest.raises(ValueError, match=r"Name must start with alphanumeric"):
            repo.exists("../probe")

    def test_exists(self, repo):
        """Should check existence correctly."""
        assert not repo.exists("test-basic")

        data = DatasetData(name="test-basic", profile="miappe", version="1.2")
        repo.save("test-basic", data)

        assert repo.exists("test-basic")

    def test_list_sorted_by_modified(self, repo):
        """Should list datasets sorted by modified time."""
        repo.save(
            "test-old",
            DatasetData(
                name="test-old",
                profile="miappe",
                version="1.2",
                modified="2024-01-01T00:00:00",
            ),
        )
        repo.save(
            "test-new",
            DatasetData(
                name="test-new",
                profile="miappe",
                version="1.2",
                modified="2024-12-31T00:00:00",
            ),
        )

        result = repo.list()
        assert len(result) == 2
        assert result[0].name == "test-new"
        assert result[1].name == "test-old"


class TestListedNewestCreatedFirst:
    """Datasets are listed by creation date, not by last modification."""

    def test_re_saving_an_old_dataset_does_not_move_it_to_the_top(self, tmp_path):
        from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository

        repo = FilesystemDatasetRepository(tmp_path)
        repo.save(
            "test-older",
            DatasetData(
                name="test-older",
                profile="isa",
                version="1.0",
                modified="2026-01-01T00:00:00",
            ),
        )
        repo.save(
            "test-newer",
            DatasetData(
                name="test-newer",
                profile="isa",
                version="1.0",
                modified="2026-02-01T00:00:00",
            ),
        )
        # Editing the older one later: modified moves, created does not.
        repo.save(
            "test-older",
            DatasetData(
                name="test-older",
                profile="isa",
                version="1.0",
                modified="2026-03-01T00:00:00",
            ),
        )
        listed = repo.list()
        assert [d.name for d in listed] == ["test-newer", "test-older"]
        older = next(d for d in listed if d.name == "test-older")
        assert older.created == "2026-01-01T00:00:00"
        assert older.modified == "2026-03-01T00:00:00"

    def test_a_file_without_a_creation_time_sorts_by_its_modified_time(self, tmp_path):
        import json

        from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository

        repo = FilesystemDatasetRepository(tmp_path)
        (tmp_path / "legacy.json").write_text(
            json.dumps(
                {
                    "name": "legacy",
                    "profile": "isa",
                    "version": "1.0",
                    "entities": [],
                    "modified": "2026-05-01T00:00:00",
                }
            )
        )
        repo.save(
            "test-fresh",
            DatasetData(
                name="test-fresh",
                profile="isa",
                version="1.0",
                modified="2026-04-01T00:00:00",
            ),
        )
        assert [d.name for d in repo.list()] == ["legacy", "test-fresh"]


def test_hub_provenance_travels_with_the_dataset(tmp_path):
    # Where a dataset went or came from is shown on the overview; it has to
    # survive save -> list -> load, and stay absent for a dataset that never
    # travelled.
    repo = FilesystemDatasetRepository(tmp_path)
    stamp = {
        "hub": "https://hub.test",
        "account": "me@example.org",
        "direction": "push",
        "at": "2026-08-26T10:00:00+00:00",
    }
    repo.save(
        "test-travelled",
        DatasetData(name="test-travelled", profile="isa", version="1.0", hub=stamp),
    )
    repo.save(
        "test-stayed", DatasetData(name="test-stayed", profile="isa", version="1.0")
    )
    assert repo.load("test-travelled").hub == stamp
    assert repo.load("test-stayed").hub is None
    by_name = {d.name: d.hub for d in repo.list()}
    assert by_name == {"test-travelled": stamp, "test-stayed": None}
