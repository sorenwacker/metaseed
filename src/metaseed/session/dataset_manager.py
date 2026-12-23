"""Dataset manager with dependency injection support.

Provides a central interface for dataset operations that integrates
with AppState and allows repository implementation to be swapped
(e.g., for metaseed-hub database backend).

DatasetManager is the synchronous manager (for filesystem, simple use cases).
It provides:
- Building dataset data from state
- Restoring state from dataset data
- Default dataset name generation

Note: Entity storage and relationship linking is now handled by ProfileFacade.
The dataset manager delegates to facade.load_from_dict() and facade.to_dict()
for loading and saving operations.
"""

from __future__ import annotations

import logging
import weakref
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Self

from metaseed.repositories.dataset_repository import (
    DatasetData,
    DatasetInfo,
    DatasetRepository,
    dataset_name_from,
    free_dataset_name,
)
from metaseed.repositories.filesystem_dataset import (
    FilesystemDatasetRepository,
)
from metaseed.session.nested_items import (
    get_nested_items_for_edit,
    nested_chain_surviving,
    reconcile_nested_rows,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from metaseed.engine.parent_links import ParentLinkReplaced, RelinkSink
    from metaseed.session.state import AppState

logger = logging.getLogger(__name__)


def _unplaced_label(entity: dict[str, Any], reason: str) -> str:
    """``Type (why)`` for a stored entity a load could not place."""
    return f"{entity.get('_type') or 'an entity'} ({reason})"


def _ignore_relink(_replaced: ParentLinkReplaced) -> None:
    """The sink of a load whose parent-link replacements another load reports."""


def refuse_unplaced(data: DatasetData) -> None:
    """Refuse a dataset whose profile cannot place every entity it holds (#513).

    Checked on a client of its own, before an import replaces the dataset that
    is open: the load would drop such an entity, and the next save write the
    loss into a file.

    Raises:
        ValueError: Naming each type the profile cannot place and why.
    """
    from metaseed.api.client import MetaseedClient

    unplaced: list[str] = []
    MetaseedClient(data.profile, data.version or None).load(
        {"entities": data.entities},
        on_skip=lambda skip: unplaced.append(
            f"{skip.entity_type or 'an entity'} ({skip.reason})"
        ),
        # The import that follows reports these; this load only checks placing.
        on_relink=_ignore_relink,
    )
    if unplaced:
        raise ValueError(
            f"{len(unplaced)} entities cannot be placed in {data.profile} "
            f"{data.version}: " + "; ".join(sorted(set(unplaced))[:5])
        )


class DatasetManager:
    """Manages dataset operations with DI support.

    Integrates a DatasetRepository with AppState to provide high-level
    dataset operations including state synchronization: building dataset
    data from state, restoring state from a dataset, and generating
    default names.
    """

    def __init__(
        self,
        repository: DatasetRepository,
        state: AppState,
        notifier: Callable[..., None] | None = None,
    ):
        """Initialize dataset manager.

        Args:
            repository: Repository implementation for storage.
            state: AppState instance for entity management.
            notifier: Called after each auto-save with ``(event="state_changed",
                dataset=..., entity_count=...)``; the web interface passes the
                broadcast to its open pages. None notifies no one.
        """
        self._repo: DatasetRepository = repository
        self._state = state
        self._notifier = notifier

    @property
    def repository(self) -> DatasetRepository:
        """Get the underlying repository."""
        return self._repo

    @property
    def state(self) -> AppState:
        """The session this manager saves and loads."""
        return self._state

    @property
    def current_dataset(self) -> str | None:
        """The dataset open in the session, as the session records it.

        Not a pointer of the manager's own: one kept beside the session's was
        cleared by a delete while the session's still named the deleted
        dataset, and the next auto-save wrote it back (#689).
        """
        return self._state.dataset_name

    @current_dataset.setter
    def current_dataset(self, name: str | None) -> None:
        """Record ``name`` as the dataset open in the session."""
        self._state.dataset_name = name

    def _get_default_dataset_name(self: Self) -> str:
        """A name for a session with no dataset open, one no dataset has.

        From the first entity's label, else ``autosave``. Taken as it came, it
        wrote over the dataset that had it (#691).
        """
        name = "autosave"
        if self._state.entity_tree:
            label = self._state.entity_tree[0].label
            if label and label != f"New {self._state.entity_tree[0].entity_type}":
                name = dataset_name_from(label, fallback=name)
        return free_dataset_name(name, (d.name for d in self._repo.list()))

    def _build_dataset_data(self: Self, name: str) -> DatasetData:
        """Build DatasetData from current state.

        Delegates to facade.to_dict() for entity serialization.
        """
        facade = self._state.get_or_create_facade()

        return DatasetData(
            name=name,
            profile=self._state.profile,
            version=self._state.version or facade.version,
            entities=facade.to_dict(),
            modified=datetime.now(UTC).isoformat(),
            catalog_metadata=self._state.catalog_metadata,
        )

    def _restore_state_from_data(
        self: Self,
        data: DatasetData,
        keep_edit: bool = False,
        on_relink: RelinkSink | None = None,
    ) -> int:
        """Restore state from DatasetData, returns loaded count.

        Delegates to facade.load_from_dict() for entity loading and linking.
        This single method handles:
        - Parent-child relationships via _parent_id/_parent_unique_id
        - Nested array linking (e.g., Study.samples)
        - Reference field linking (e.g., File.run_ref -> Run.alias)

        Args:
            data: The dataset to restore.
            keep_edit: Whether the record open in the form survives the
                restore. True when the dataset already open is reloaded from
                disk (the graph and validation polls do this every tick). The
                edit is kept as long as the record still exists in the reloaded
                data; its nested rows are reconciled with the reloaded children
                and the nested-edit chain survives only where its row did.
            on_relink: Receives each parent link the load set from the record
                that holds it (#879). A reload of the open dataset passes
                none and reports nothing, as its opening already did.
        """
        from metaseed.facade import ProfileFacade

        editing_node_id = self._state.editing_node_id
        kept_rows = self._state.current_nested_items
        nested_stack = self._state.nested_edit_stack
        rows_before = self._nested_rows_of(editing_node_id) if keep_edit else {}

        # Built before the session is touched, so a load that raises leaves the
        # open dataset as it was. An empty version means the latest.
        facade = ProfileFacade(data.profile, data.version or None)
        unplaced: list[str] = []
        loaded_count = facade.load_from_dict(
            data.entities,
            lambda entity, reason: unplaced.append(_unplaced_label(entity, reason)),
            on_relink=on_relink or (_ignore_relink if keep_edit else None),
        )
        # The same dataset stays open: the polling routes restore on every
        # tick, and a cleared name sent the next auto-save to another file.
        self._state.open_dataset(
            data.profile,
            data.version,
            facade=facade,
            catalog_metadata=data.catalog_metadata,
            name=self.current_dataset,
            unplaced=unplaced,
        )

        if keep_edit and editing_node_id in self._state.nodes_by_id:
            rows = reconcile_nested_rows(
                kept_rows, rows_before, self._nested_rows_of(editing_node_id)
            )
            self._state.editing_node_id = editing_node_id
            self._state.current_nested_items = rows
            self._state.nested_edit_stack = nested_chain_surviving(
                nested_stack, kept_rows, rows
            )

        return loaded_count

    def _nested_rows_of(self: Self, node_id: str | None) -> dict[str, list[Any]]:
        """The nested rows the form would show for ``node_id``, as stored now."""
        node = self._state.nodes_by_id.get(node_id) if node_id else None
        if node is None:
            return {}
        facade = self._state.get_or_create_facade()
        helper = facade.get_helper(node.entity_type)
        if helper is None:
            return {}
        return get_nested_items_for_edit(node, helper, facade)

    def import_data(
        self: Self, data: DatasetData, on_relink: RelinkSink | None = None
    ) -> DatasetInfo:
        """Restore state from in-memory dataset data, e.g. an uploaded file.

        Unlike load_dataset, the data does not originate from the repository
        and is not marked as the current saved dataset.

        Args:
            data: Parsed dataset contents to load into the state.
            on_relink: Receives each parent link the import set from the
                record that holds it (#879).

        Returns:
            DatasetInfo summarizing the imported dataset.
        """
        refuse_unplaced(data)
        loaded_count = self._restore_state_from_data(data, on_relink=on_relink)
        return DatasetInfo(
            name=data.name,
            profile=data.profile,
            version=data.version,
            entity_count=loaded_count,
            modified=data.modified,
            created=data.created,
        )

    def list_datasets(self: Self) -> list[DatasetInfo]:
        """List all saved datasets.

        Returns:
            List of DatasetInfo summaries.
        """
        return self._repo.list()

    def save_dataset(self: Self, name: str) -> DatasetInfo:
        """Save current state as a named dataset.

        Args:
            name: Dataset name.

        Returns:
            DatasetInfo for the saved dataset.

        Raises:
            ValueError: If name is invalid.
        """
        error = DatasetRepository.validate_name(name)
        if error:
            raise ValueError(error)

        if self._state.unplaced:
            raise ValueError(
                f"The open dataset holds {len(self._state.unplaced)} entities "
                f"{self._state.profile} {self._state.version or ''} cannot place, "
                "and saving would delete them from the file: "
                + "; ".join(sorted(set(self._state.unplaced))[:5])
            )
        data = self._build_dataset_data(name)
        result = self._repo.save(name, data)
        self.current_dataset = name
        return result

    def load_dataset(self: Self, name: str) -> DatasetInfo:
        """Load a dataset into the state.

        Args:
            name: Dataset name to load.

        Returns:
            DatasetInfo for the loaded dataset.

        Raises:
            FileNotFoundError: If dataset doesn't exist.
        """
        data = self._repo.load(name)
        # The same dataset reloaded from disk is not a change of dataset.
        reloading = name == self.current_dataset
        loaded_count = self._restore_state_from_data(data, keep_edit=reloading)
        self.current_dataset = name

        return DatasetInfo(
            name=name,
            profile=data.profile,
            version=data.version,
            entity_count=loaded_count,
            modified=data.modified,
            created=data.created,
            skipped_count=len(self._state.unplaced),
            undeclared=self._undeclared_counts(),
        )

    def _undeclared_counts(self: Self) -> dict[str, int]:
        """Stored values per ``Type.field`` the loaded profile does not define."""
        counts: dict[str, int] = {}
        for node in self._state.get_or_create_facade().list_entities():
            for field_name in node.undeclared:
                key = f"{node.entity_type}.{field_name}"
                counts[key] = counts.get(key, 0) + 1
        return dict(sorted(counts.items()))

    def delete_dataset(self: Self, name: str) -> bool:
        """Delete a dataset; deleting the open one closes it.

        Closed, the session holds no dataset and no entities, so the next
        edit's auto-save has nothing to write the deleted file back from (#689).

        Args:
            name: Dataset name to delete.

        Returns:
            True if deleted, False if not found.
        """
        result = self._repo.delete(name)
        if result and self.current_dataset == name:
            self._state.reset()
        return result

    def dataset_exists(self: Self, name: str) -> bool:
        """Check if a dataset exists.

        Args:
            name: Dataset name to check.

        Returns:
            True if exists, False otherwise.
        """
        return self._repo.exists(name)

    def auto_save(self: Self) -> str | None:
        """Auto-save the current state.

        Saves to the current dataset if one is loaded, otherwise derives
        a name from the first entity's label. A failed save leaves the edit in
        the session and is returned, not raised: the edit itself succeeded,
        and the caller reports that it was not written.

        Returns:
            None if the dataset was saved, otherwise the reason it was not.
        """
        name = self.current_dataset or self._get_default_dataset_name()

        try:
            result = self.save_dataset(name)
        except (ValueError, OSError) as e:
            logger.warning("Auto-save of dataset %r failed: %s", name, e)
            return str(e)

        if self._notifier is not None:
            self._notifier(
                event="state_changed",
                dataset=name,
                entity_count=result.entity_count,
            )
        return None


class DatasetManagerFactory:
    """Factory for creating DatasetManager instances tied to AppState.

    Manages one DatasetManager per live AppState. The manager is held for as
    long as its state lives and evicted by a finalizer when the state is
    collected — held weakly, it vanished between requests and every access
    rebuilt it with its per-manager attributes reset.

    Usage:
        factory = DatasetManagerFactory()
        manager = factory.get_manager(state)
    """

    def __init__(
        self,
        sync_repo: DatasetRepository | None = None,
        notifier: Callable[..., None] | None = None,
    ) -> None:
        """Initialize factory with an optional custom repository.

        Args:
            sync_repo: Sync repository implementation (default: FilesystemDatasetRepository).
            notifier: Passed to every manager this factory creates; see
                :class:`DatasetManager`. The web interface sets it on the
                factory it is composed with when the host gave none.
        """
        self._sync_repo = sync_repo or FilesystemDatasetRepository()
        self.notifier = notifier
        # Held strongly for as long as the state lives, evicted by a finalizer
        # on the state. The previous WeakValueDictionary held the *manager*
        # weakly keyed by id(state): nothing referenced the manager between
        # requests, so it was collected between calls and every access built a
        # fresh one — `manager.current_dataset` silently reset — and an id()
        # key could even collide with a new state at a reused address.
        self._managers: dict[int, DatasetManager] = {}

    @property
    def sync_repo(self) -> DatasetRepository:
        """Get the sync repository."""
        return self._sync_repo

    def get_manager(self: Self, state: AppState) -> DatasetManager:
        """Get or create a DatasetManager for the given state.

        Args:
            state: AppState instance to create manager for.

        Returns:
            DatasetManager instance tied to the state.
        """
        state_id = id(state)
        manager = self._managers.get(state_id)
        if manager is None:
            manager = DatasetManager(self._sync_repo, state, self.notifier)
            self._managers[state_id] = manager
            # Evict when the state goes away, so the id cannot be reused by a
            # different state while the old manager still answers for it.
            weakref.finalize(state, self._managers.pop, state_id, None)
        return manager
