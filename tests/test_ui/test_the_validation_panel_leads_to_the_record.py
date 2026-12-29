"""The validation panel names fields as people read them, and leads to the record (261229).

Found validating a dataset in a browser: the panel listed
"`contacts`: 'contacts' must have at least 1 item(s), but has 0" under a
heading that went nowhere. Each error now carries its field's label, the
heading opens the record's form, and a count reads "1 item".
See docs/getting-started/quickstart.md and docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def test_an_error_carries_its_field_label() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post(
        "/new-dataset",
        data={"profile": "miappe", "version": "1.2", "dataset": "test-panel"},
    )
    client.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "INV-1", "title": "Wheat"},
    )

    result = client.get("/api/validate").json()
    investigation = next(
        r for r in result["results"] if r["entity_type"] == "Investigation"
    )
    contacts = next(e for e in investigation["errors"] if e["field"] == "contacts")

    assert contacts["field_label"] == "Contacts"
    assert contacts["message"] == "'contacts' must have at least 1 item, but has 0"
