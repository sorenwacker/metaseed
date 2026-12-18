"""A number the form cannot read is kept as typed and flagged, not erased (#833).

The edit replaces the record with the form's values. An integer or float the
form could not parse was left out of them, so the stored value disappeared and
the page said "Saved" (review R090). Saving is never blocked by validation, so
the value is kept as typed and the save is reported as an incomplete draft.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import default_datasets_dir
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

_DATASET = "test-unreadable-number"


def _opened() -> TestClient:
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
                    },
                    {
                        "_type": "Study",
                        "_node_id": "study",
                        "_parent_id": "inv",
                        "unique_id": "STU-1",
                        "title": "Field trial",
                        "latitude": 51.5,
                    },
                ],
            }
        )
    )
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.get(f"/dataset/{_DATASET}/edit")
    return client


def _stored_study() -> dict:
    data = json.loads((default_datasets_dir() / f"{_DATASET}.json").read_text())
    return next(e for e in data["entities"] if e["_type"] == "Study")


def test_an_unreadable_number_is_kept_and_the_save_is_a_draft() -> None:
    client = _opened()

    page = client.put(
        "/entity/study",
        data={
            "_entity_type": "Study",
            "unique_id": "STU-1",
            "title": "Field trial",
            "latitude": "north",
        },
    ).text

    assert _stored_study()["latitude"] == "north"
    assert "Saved draft Study" in page
