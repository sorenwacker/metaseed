"""A version saved again in the Builder reaches the dataset open on it (261231).

Walking the SEEK tutorial, a field added to *Pot trial* 1.0 in the Builder and
saved under the same version did not appear in the Sources table of the
dataset open on 1.0 until the application was restarted: the session kept the
specification the dataset was opened with. **Save** answered with the file's
full path. See docs/specification/system-specification.md, *Pages in the web
interface*.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from tests.test_upgrade import PROFILE, dataset, install

NAME = "test-trial-open"


def _saved_with_a_new_field(
    tmp_path: Path, monkeypatch
) -> tuple[TestClient, AppState, str]:
    """The dataset open on 1.0, and 1.0 saved again with Plot's pot_volume."""
    install(tmp_path, monkeypatch, ("1.0",))
    FilesystemDatasetRepository().save(NAME, dataset())
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    assert client.get(f"/dataset/{NAME}/edit").status_code == 200
    client.post(f"/spec-builder/clone/{PROFILE}/1.0")
    client.post(
        "/spec-builder/entity/Plot/field",
        data={"name": "pot_volume", "field_type": "string"},
    )
    saved = client.post("/spec-builder/save")
    return client, state, saved.text


def test_the_open_dataset_shows_the_new_field(tmp_path: Path, monkeypatch) -> None:
    client, state, _ = _saved_with_a_new_field(tmp_path, monkeypatch)

    (trial,) = [n for n in state.nodes_by_id.values() if n.entity_type == "Trial"]
    form = client.get(f"/form/Trial/{trial.id}").text

    assert "Pot volume" in form


def test_save_names_the_specification_not_its_file(tmp_path: Path, monkeypatch) -> None:
    _, _, answer = _saved_with_a_new_field(tmp_path, monkeypatch)

    text = " ".join(re.sub(r"<[^>]+>", " ", answer).split())
    assert text == "Saved Test trial 1.0", answer
