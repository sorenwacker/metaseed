"""metaseed's editor tables leave out the column naming the parent (ADR 013, amended).

Every row of a table under a record names that record, which the page already
names, so the column repeated one value down the table (owner, 2026-12-29).
The row keeps the value, and no route writes it: a paste or a block fill over
it would move a row to another parent.
A label's note lists the profile's rules for a profile loaded by name, which
``facade.profile_spec`` (``None`` there) left out.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _open_investigation() -> tuple[TestClient, AppState, str]:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    root = next(n for n in state.nodes_by_id.values() if not n.parent_id)
    html = client.get(f"/form/{root.entity_type}/{root.id}").text
    return client, state, html


def _investigation_form() -> str:
    return _open_investigation()[2]


def test_the_inline_table_leaves_out_the_column_naming_the_parent() -> None:
    _client, state, html = _open_investigation()

    table = html.split('data-testid="inline-table-studies"')[1].split("</table>")[0]
    assert 'data-col="title"' in table
    assert 'data-col="investigation_id"' not in table
    assert state.current_nested_items["studies"][0].get("investigation_id")


def test_the_nested_table_and_its_bulk_menu_leave_it_out() -> None:
    client, _state, _ = _open_investigation()

    html = client.get("/table/Investigation/studies").text

    assert 'data-col="title"' in html
    assert 'data-col="investigation_id"' not in html
    assert '<option value="investigation_id">' not in html
    assert '<option value="title">Title</option>' in html


@pytest.mark.parametrize(
    ("path", "data"),
    [
        (
            "/table/Investigation/studies/paste",
            {
                "changes": json.dumps(
                    [{"idx": 0, "field": "investigation_id", "value": "test-other"}]
                )
            },
        ),
        ("/table/Investigation/studies/row/0/cell", {"investigation_id": "test-other"}),
        (
            "/table/Investigation/studies/bulk",
            {
                "bulk-edit-field": "investigation_id",
                "bulk-edit-value": "test-other",
                "indices": "0",
            },
        ),
    ],
)
def test_no_route_writes_the_column_naming_the_parent(
    path: str, data: dict[str, str]
) -> None:
    client, state, _ = _open_investigation()
    before = state.current_nested_items["studies"][0].get("investigation_id")

    client.post(path, data=data)

    assert state.current_nested_items["studies"][0].get("investigation_id") == before


def test_a_label_note_lists_the_profiles_rules() -> None:
    html = _investigation_form()

    assert "Rules: Unique IDs must contain no whitespace" in html
