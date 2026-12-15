"""Deleting the open dataset closes it; the next edit does not write it back (#689).

A dataset manager kept its own pointer to the open dataset beside the
session's. A delete cleared the manager's, the session's still named the
deleted dataset, and the next edit's auto-save copied it back and wrote the
file again: the delete was undone without a word.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.ui.app import create_app
from metaseed.ui.state import AppState


def _open_dataset() -> tuple[AppState, TestClient]:
    state = AppState(profile="miappe", version="1.2")
    state.add_node(
        "Investigation",
        {"unique_id": "INV-1", "title": "Delete me"},
        skip_validation=True,
    )
    client = TestClient(create_app(state))
    assert (
        client.post("/api/datasets/save", json={"name": "test-to-delete"}).status_code
        == 200
    )
    client.get("/dataset/test-to-delete/edit")
    return state, client


def test_an_edit_after_deleting_the_open_dataset_does_not_write_it_back() -> None:
    state, client = _open_dataset()

    assert client.delete("/api/datasets/test-to-delete").json() == {"status": "deleted"}
    state.add_node(
        "Investigation",
        {"unique_id": "INV-2", "title": "An edit"},
        skip_validation=True,
    )
    client.app.state.dataset_factory.get_manager(state).auto_save()

    assert not FilesystemDatasetRepository().exists("test-to-delete")


def test_deleting_the_open_dataset_closes_it() -> None:
    state, client = _open_dataset()

    client.delete("/api/datasets/test-to-delete")

    assert (state._current_dataset, len(state.nodes_by_id)) == (None, 0)


def test_deleting_another_dataset_leaves_the_open_one_open() -> None:
    state, client = _open_dataset()
    repo = FilesystemDatasetRepository()
    repo.save("test-other", repo.load("test-to-delete"))

    client.delete("/api/datasets/test-other")

    assert (state._current_dataset, len(state.nodes_by_id)) == ("test-to-delete", 1)
