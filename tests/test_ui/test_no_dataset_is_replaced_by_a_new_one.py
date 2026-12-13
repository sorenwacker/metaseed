"""A new dataset never takes the place of a saved one with the same name (#656).

Naming a new dataset after a saved one pointed the session at it, and the
first record saved replaced it: 50 entities became 1. *Load Example* saved
over ``<profile>-<version>-example`` every time, so a user who built on the
example lost that work by loading it again.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import default_datasets_dir
from metaseed.ui.app import create_app
from metaseed.ui.datasets import get_current_dataset_name
from metaseed.ui.state import AppState

EXAMPLE = "miappe-1_2-example"


def _saved(name: str) -> Path:
    return default_datasets_dir() / f"{name}.json"


def _entity_count(name: str) -> int:
    return len(json.loads(_saved(name).read_text())["entities"])


def _mark_as_changed(name: str) -> None:
    data = json.loads(_saved(name).read_text())
    data["entities"] = data["entities"][:1]
    _saved(name).write_text(json.dumps(data))


def test_loading_the_example_again_keeps_the_changed_one() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.get("/load-example/miappe/1.2")
    _mark_as_changed(EXAMPLE)

    client.get("/load-example/miappe/1.2")

    assert _entity_count(EXAMPLE) == 1
    assert _entity_count(f"{EXAMPLE}-2") > 1
    assert get_current_dataset_name(state) == f"{EXAMPLE}-2"


def test_a_new_dataset_named_after_a_saved_one_is_refused() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.get("/load-example/miappe/1.2")
    before = _entity_count(EXAMPLE)
    open_entities = len(state.nodes_by_id)

    response = client.get(
        "/form/Investigation",
        params={"profile": "miappe", "version": "1.2", "dataset": EXAMPLE},
    )

    assert "already exists" in response.text
    assert 'data-testid="dataset-name-step"' in response.text
    assert len(state.nodes_by_id) == open_entities
    client.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "test-new", "title": "x"},
    )
    assert _entity_count(EXAMPLE) >= before
