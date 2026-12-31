"""A record's Save names it as it was saved (261231).

Walking the SEEK tutorial, the Investigation *Pot trial 2026* renamed to *Pot
trial 2026 (1.1)* answered *Saved Investigation: Pot trial 2026*: the answer
read the record's label before the new values were stored. See
docs/specification/system-specification.md, *Saving rows in the web interface*.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def test_a_renamed_record_is_saved_under_its_new_name() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    study = next(n for n in state.nodes_by_id.values() if n.entity_type == "Study")
    named_by = next(k for k, v in study.data.items() if v == study.label)

    saved = client.put(
        f"/entity/{study.id}", data={**study.data, named_by: "STU-2024-WHEAT-FT02"}
    )

    assert "Saved Study: STU-2024-WHEAT-FT02" in saved.text
