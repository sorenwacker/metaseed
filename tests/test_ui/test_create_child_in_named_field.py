"""The edit form adds a child to one named parent field (ADR 006).

A SEEK Study holds Persons in three fields; the refusal of a child that
names no field when several could hold it is the library's
(``tests/test_facade/test_a_child_keeps_its_parent_field.py``). The form offered one "+ Person"
button, and the new Person went into whichever field matched first, so every
experimentalist was saved as the person responsible. Each field now has its
own table and its own **+ Add**; the second row of add buttons below the
tables was removed (2026-12-29).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app

PERSON = {
    "_entity_type": "Person",
    "identifier": "P-1",
    "first_name": "Ada",
    "last_name": "Example",
}


def _client_with_study() -> tuple[TestClient, AppState, str]:
    state = AppState(profile="seek", version="1.0")
    client = TestClient(create_app(state))
    investigation = state.add_node(
        "Investigation",
        {"identifier": "INV-1", "project_id": "1", "title": "I", "description": "I"},
        skip_validation=True,
    )
    study = state.add_node(
        "Study",
        {"identifier": "STU-1", "title": "S", "description": "S"},
        parent_id=investigation.id,
        skip_validation=True,
    )
    return client, state, study.id


def test_each_field_is_added_to_from_its_own_table() -> None:
    """One add button per field, the table's: no second button repeats it."""
    client, _state, study_id = _client_with_study()

    html = client.get(f"/form/Study/{study_id}").text

    for field in ("person_responsible", "experimentalists", "creators"):
        assert f'data-testid="inline-add-row-{field}"' in html
        assert f'hx-post="/table/Study/{field}/row"' in html
    assert "btn-add-child-" not in html
    assert "Add child entity" not in html


def test_a_row_added_to_one_field_is_saved_into_that_field() -> None:
    """+ Add in *Experimentalists*, fill the row, Save: the Person is an experimentalist."""
    client, state, study_id = _client_with_study()
    client.get(f"/form/Study/{study_id}")
    client.post(
        "/table/Study/experimentalists/row",
        headers={"HX-Target": "inline-table-body-experimentalists"},
    )
    client.post(
        "/table/Study/experimentalists/row/0/cell",
        data={key: value for key, value in PERSON.items() if not key.startswith("_")},
    )

    client.put(
        f"/entity/{study_id}",
        data={"identifier": "STU-1", "title": "S", "description": "S"},
    )

    from metaseed.ui.helpers import get_nested_items_for_edit

    study = state.nodes_by_id[study_id]
    assert [c.parent_field for c in study.children] == ["experimentalists"]
    tables = get_nested_items_for_edit(study, state.get_or_create_client())
    assert [row["identifier"] for row in tables["experimentalists"]] == ["P-1"]
    assert not tables.get("person_responsible")
