"""Tests for DatasetManager and DatasetManagerFactory."""

from unittest.mock import MagicMock, patch

import pytest

from metaseed.repositories.dataset_repository import (
    DatasetData,
    DatasetInfo,
    DatasetRepository,
)
from metaseed.session.dataset_manager import DatasetManager, DatasetManagerFactory
from metaseed.session.state import AppState
from metaseed.ui.dataset_access import resolve_dataset_manager


class MockDatasetRepository(DatasetRepository):
    """Mock repository for testing."""

    def __init__(self):
        self.datasets: dict[str, DatasetData] = {}

    def list(self) -> list[DatasetInfo]:
        return [
            DatasetInfo(
                name=name,
                profile=data.profile,
                version=data.version,
                entity_count=len(data.entities),
                modified=data.modified,
            )
            for name, data in self.datasets.items()
        ]

    def save(self, name: str, data: DatasetData) -> DatasetInfo:
        error = self.validate_name(name)
        if error:
            raise ValueError(error)
        self.datasets[name] = data
        return DatasetInfo(
            name=name,
            profile=data.profile,
            version=data.version,
            entity_count=len(data.entities),
            modified=data.modified,
        )

    def load(self, name: str) -> DatasetData:
        if name not in self.datasets:
            raise FileNotFoundError(f"Dataset not found: {name}")
        return self.datasets[name]

    def delete(self, name: str) -> bool:
        if name in self.datasets:
            del self.datasets[name]
            return True
        return False

    def exists(self, name: str) -> bool:
        return name in self.datasets


class TestDatasetManager:
    """Tests for DatasetManager class."""

    @pytest.fixture
    def manager(self):
        """Create manager with mock repository."""
        repo = MockDatasetRepository()
        state = AppState(profile="miappe")
        return DatasetManager(repo, state)

    def test_list_datasets_empty(self, manager):
        """Should return empty list initially."""
        result = manager.list_datasets()
        assert result == []

    def test_save_dataset(self, manager):
        """Should save current state."""
        result = manager.save_dataset("test-basic")

        assert result.name == "test-basic"
        assert result.profile == "miappe"
        assert manager.current_dataset == "test-basic"

    def test_save_with_entities(self, manager):
        """Should save state with entities."""
        facade = manager._state.get_or_create_facade()
        inv = facade.Investigation.create(
            unique_id="INV-001",
            title="Test Investigation",
        )
        manager._state.add_node("Investigation", inv)

        result = manager.save_dataset("test-with-entities")

        assert result.entity_count == 1

    def test_save_invalid_name(self, manager):
        """Should reject invalid names."""
        with pytest.raises(ValueError, match=r"Dataset name is required"):
            manager.save_dataset("")

        with pytest.raises(ValueError, match=r"Name must start with alphanumeric"):
            manager.save_dataset("invalid name")

    def test_load_dataset(self, manager):
        """Should load dataset into state."""
        # Save first
        manager.save_dataset("test-basic")

        # Create a new state/manager to load into
        new_state = AppState(profile="isa")
        new_manager = DatasetManager(manager._repo, new_state)

        result = new_manager.load_dataset("test-basic")

        assert result.name == "test-basic"
        assert new_manager.current_dataset == "test-basic"
        assert new_state.profile == "miappe"

    def test_load_empty_version_falls_back_to_latest(self, manager):
        """Loading a dataset with an empty version pins state to None, not "".

        AppState treats version=None as "use latest"; an empty string is a
        concrete version that breaks model/entity resolution. Importing a
        dataset without a version must normalize to None.
        """
        manager._repo.datasets["no-version"] = DatasetData(
            name="no-version",
            profile="miappe",
            version="",
            entities={},
            modified="",
        )

        new_state = AppState(profile="miappe")
        new_manager = DatasetManager(manager._repo, new_state)
        new_manager.load_dataset("no-version")

        assert new_state.version is None

    def test_load_nonexistent(self, manager):
        """Should raise error for nonexistent dataset."""
        with pytest.raises(FileNotFoundError):
            manager.load_dataset("nonexistent")

    def test_delete_dataset(self, manager):
        """Should delete dataset."""
        manager.save_dataset("test-to-delete")
        assert manager.dataset_exists("test-to-delete")

        result = manager.delete_dataset("test-to-delete")

        assert result is True
        assert not manager.dataset_exists("test-to-delete")

    def test_delete_current_clears_name(self, manager):
        """Deleting current dataset should clear current_dataset."""
        manager.save_dataset("test-current")
        assert manager.current_dataset == "test-current"

        manager.delete_dataset("test-current")

        assert manager.current_dataset is None

    def test_delete_nonexistent(self, manager):
        """Should return False for nonexistent."""
        result = manager.delete_dataset("nonexistent")
        assert result is False

    def test_dataset_exists(self, manager):
        """Should check existence correctly."""
        assert not manager.dataset_exists("test-basic")

        manager.save_dataset("test-basic")

        assert manager.dataset_exists("test-basic")

    def test_current_dataset_property(self, manager):
        """Should track current dataset."""
        assert manager.current_dataset is None

        manager.save_dataset("test-first")
        assert manager.current_dataset == "test-first"

        manager.current_dataset = "second"
        assert manager.current_dataset == "second"

        manager.current_dataset = None
        assert manager.current_dataset is None


class TestDatasetManagerFactory:
    """Tests for DatasetManagerFactory class."""

    def test_factory_creates_manager(self):
        """Factory should create manager for state."""
        factory = DatasetManagerFactory()
        state = AppState(profile="miappe")

        manager = factory.get_manager(state)

        assert isinstance(manager, DatasetManager)
        assert manager._state is state

    def test_factory_uses_custom_repository(self):
        """Factory should use custom repository."""
        custom_repo = MockDatasetRepository()
        factory = DatasetManagerFactory(sync_repo=custom_repo)
        state = AppState(profile="miappe")

        manager = factory.get_manager(state)

        assert manager.repository is custom_repo

    def test_factory_reuses_manager_for_same_state(self):
        """Factory should return same manager for same state."""
        factory = DatasetManagerFactory()
        state = AppState(profile="miappe")

        manager1 = factory.get_manager(state)
        manager2 = factory.get_manager(state)

        assert manager1 is manager2

    def test_factory_creates_new_manager_for_different_state(self):
        """Factory should create new manager for different state."""
        factory = DatasetManagerFactory()
        state1 = AppState(profile="miappe")
        state2 = AppState(profile="isa")

        manager1 = factory.get_manager(state1)
        manager2 = factory.get_manager(state2)

        assert manager1 is not manager2

    def test_factory_default_repository(self):
        """Factory should use FilesystemDatasetRepository by default."""
        with patch(
            "metaseed.session.dataset_manager.FilesystemDatasetRepository"
        ) as MockRepo:
            mock_repo = MagicMock()
            MockRepo.return_value = mock_repo

            factory = DatasetManagerFactory()
            state = AppState(profile="miappe")
            manager = factory.get_manager(state)

            assert manager.repository is mock_repo

    def test_sync_repo_property(self):
        """Factory should expose sync_repo property."""
        custom_repo = MockDatasetRepository()
        factory = DatasetManagerFactory(sync_repo=custom_repo)

        assert factory.sync_repo is custom_repo


class TestAutoSaveNotifies:
    """An auto-save tells whoever composed the session (ADR 009, #795).

    The manager once imported the web interface's websocket broadcast itself,
    so the core session depended on the web application.
    """

    def test_an_auto_save_calls_the_injected_notifier(self, tmp_path) -> None:
        from metaseed.repositories.filesystem_dataset import (
            FilesystemDatasetRepository,
        )

        heard: list[dict] = []
        factory = DatasetManagerFactory(
            sync_repo=FilesystemDatasetRepository(tmp_path),
            notifier=lambda **event: heard.append(event),
        )
        state = AppState(profile="miappe")
        state.dataset_name = "test-heard"

        assert factory.get_manager(state).auto_save() is None
        assert heard == [
            {"event": "state_changed", "dataset": "test-heard", "entity_count": 0}
        ]

    def test_the_web_interface_gives_its_factory_the_broadcast(self, tmp_path) -> None:
        from metaseed.repositories.filesystem_dataset import (
            FilesystemDatasetRepository,
        )
        from metaseed.ui.app import create_app
        from metaseed.ui.websocket import notify_state_changed

        factory = DatasetManagerFactory(sync_repo=FilesystemDatasetRepository(tmp_path))
        create_app(dataset_factory=factory)

        assert factory.notifier is notify_state_changed


class TestResolveDatasetManager:
    """resolve_dataset_manager uses the factory the app was composed with (#695)."""

    def test_the_manager_comes_from_the_app_s_factory(self) -> None:
        from types import SimpleNamespace

        factory = DatasetManagerFactory(sync_repo=MockDatasetRepository())
        app = SimpleNamespace(state=SimpleNamespace(dataset_factory=factory))
        state = AppState(profile="miappe")

        assert resolve_dataset_manager(app, state) is factory.get_manager(state)


class TestLoadKeepsCatalogMetadata:
    """`_restore_state_from_data` set the loaded catalog metadata, then called
    `reset()` — which clears catalog metadata. Loading a dataset therefore
    wiped the very catalog card it was loading; the next save persisted the
    wipe."""

    def test_loading_a_dataset_keeps_its_catalog(self) -> None:
        from unittest.mock import Mock

        from metaseed.repositories.dataset_repository import (
            CatalogMetadata,
            DatasetData,
        )
        from metaseed.session.dataset_manager import DatasetManager
        from metaseed.session.state import AppState

        state = AppState(profile="miappe", version="1.1")
        manager = DatasetManager(Mock(), state)
        catalog = CatalogMetadata(title="Wheat drought study")
        data = DatasetData(
            name="withcard",
            profile="miappe",
            version="1.1",
            entities=[],
            catalog_metadata=catalog,
        )

        manager._restore_state_from_data(data)

        assert state.catalog_metadata is not None
        assert state.catalog_metadata.title == "Wheat drought study"


def test_the_open_datasets_name_has_one_spelling() -> None:
    """``AppState.dataset_name`` is the record; no private field or accessor pair beside it (#794)."""
    import ast
    from pathlib import Path

    from metaseed.session.state import AppState

    root = Path(__file__).resolve().parents[2]
    sources = [
        *(root / "src").rglob("*.py"),
        *(root / "packages").glob("*/src/**/*.py"),
    ]
    other = sorted(
        f"{path.relative_to(root)}:{node.lineno}"
        for path in sources
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if (isinstance(node, ast.Attribute) and node.attr == "_current_dataset")
        or (
            isinstance(node, ast.FunctionDef)
            and node.name in {"get_current_dataset_name", "set_current_dataset_name"}
        )
    )
    assert AppState().dataset_name is None
    assert other == []
