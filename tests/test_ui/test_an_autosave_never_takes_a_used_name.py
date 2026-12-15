"""An auto-save with no dataset open never takes a dataset's name (#691).

The name was derived from the first record's label, or `autosave`, and saved
under as it came: a record labelled like an existing dataset was written over
that dataset, and two sessions with no dataset open wrote over each other.
"""

from __future__ import annotations

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.ui.dataset_manager import DatasetManagerFactory
from metaseed.ui.state import AppState


def _session_with(unique_id: str, title: str) -> AppState:
    state = AppState(profile="miappe", version="1.2")
    state.add_node(
        "Investigation", {"unique_id": unique_id, "title": title}, skip_validation=True
    )
    return state


def auto_save(state: AppState) -> str | None:
    return DatasetManagerFactory().get_manager(state).auto_save()


def _titles(name: str) -> list[str]:
    return [e.get("title") for e in FilesystemDatasetRepository().load(name).entities]


def test_a_label_naming_an_existing_dataset_is_saved_beside_it() -> None:
    kept = _session_with("INV-kept", "Keep me")
    kept._current_dataset = "test-study"
    assert auto_save(kept) is None
    state = _session_with("test-study", "New record")

    assert auto_save(state) is None

    assert _titles("test-study") == ["Keep me"]
    assert state._current_dataset == "test-study-2"
    assert _titles("test-study-2") == ["New record"]


def test_a_second_session_does_not_write_over_the_first() -> None:
    first = _session_with("test-same", "First")
    second = _session_with("test-same", "Second")

    assert auto_save(first) is None
    assert auto_save(second) is None

    assert (first._current_dataset, second._current_dataset) == (
        "test-same",
        "test-same-2",
    )
    assert (_titles("test-same"), _titles("test-same-2")) == (["First"], ["Second"])


def test_the_open_dataset_is_saved_under_its_own_name() -> None:
    state = _session_with("test-open", "First")
    assert auto_save(state) is None
    state.add_node(
        "Investigation", {"unique_id": "INV-2", "title": "Second"}, skip_validation=True
    )

    assert auto_save(state) is None

    assert state._current_dataset == "test-open"
    assert _titles("test-open") == ["First", "Second"]
