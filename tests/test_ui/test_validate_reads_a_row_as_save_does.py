"""Validate reads an inline row the way Save does (#668).

A row is added with every cell blank. Save dropped the blank cells; Validate
checked them as the value "", so an Investigation whose contact and study rows
left optional cells empty failed Validate with nine errors and saved without
one. The browser test that should have caught it accepted either outcome.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _blank_row(columns: list[str], **filled: str) -> dict[str, object]:
    return {"_idx": 0, **dict.fromkeys(columns, ""), **filled}


def test_blank_optional_cells_are_not_validated() -> None:
    state = AppState(profile="miappe", version="1.2")
    state.current_nested_items = {
        "contacts": [
            _blank_row(
                ["name", "email", "orcid", "investigation_id"],
                name="Test Contact",
                investigation_id="INV-1",
            )
        ],
        "studies": [
            _blank_row(
                ["unique_id", "title", "altitude", "latitude", "start_date"],
                unique_id="STU-1",
                title="Study",
                investigation_id="INV-1",
            )
        ],
    }
    client = TestClient(create_app(state))

    response = client.post(
        "/validate",
        data={"_entity_type": "Investigation", "unique_id": "INV-1", "title": "Inv"},
    )

    assert 'data-testid="validation-success"' in response.text, response.text
