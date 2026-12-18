"""The entity form shows a stored value the profile does not define, and removes it.

The engine keeps such a value so a save does not lose it, and validation
reports it (docs/api/client.md). Without a place in the form, the report could
never be resolved from the web interface: the value is invisible to every
field control.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import default_datasets_dir
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

_DATASET = "test-undeclared-value"


def _write_dataset() -> None:
    path = default_datasets_dir() / f"{_DATASET}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "name": _DATASET,
                "profile": "miappe",
                "version": "1.2",
                "entities": [
                    {
                        "_type": "Investigation",
                        "_node_id": "inv",
                        "unique_id": "INV-1",
                        "title": "Drought",
                        "retired_note": "kept",
                    }
                ],
            }
        )
    )


def _stored() -> dict:
    data = json.loads((default_datasets_dir() / f"{_DATASET}.json").read_text())
    (entity,) = data["entities"]
    return entity


def _opened() -> TestClient:
    _write_dataset()
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.get(f"/dataset/{_DATASET}/edit")
    return client


def test_the_form_lists_it_under_not_in_this_profile() -> None:
    page = _opened().get("/form/Investigation/inv").text

    assert "Not in this profile" in page
    assert 'data-testid="undeclared-retired_note"' in page
    assert "kept" in page


def test_saving_the_form_keeps_it() -> None:
    client = _opened()

    client.put(
        "/entity/inv",
        data={"_entity_type": "Investigation", "unique_id": "INV-1", "title": "Heat"},
    )

    stored = _stored()
    assert stored["title"] == "Heat"
    assert stored["retired_note"] == "kept"


def test_remove_takes_it_out_of_the_saved_dataset() -> None:
    client = _opened()

    page = client.delete("/entity/inv/undeclared/retired_note").text

    assert "retired_note" not in _stored()
    assert 'data-testid="undeclared-retired_note"' not in page
