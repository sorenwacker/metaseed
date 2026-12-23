"""metaseed's editor shows what the shared table builder gives it (ADR 013, hub #397).

The column naming the parent is shown read-only, as in metaseed-hub; metaseed's
editor used to leave it out. Shown, it is not an editable cell, and no route
writes it: a paste or a block fill over it would move a row to another parent.
A label's note lists the profile's rules for a profile loaded by name, which
``facade.profile_spec`` (``None`` there) left out.
"""

from __future__ import annotations

import json
import re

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


def test_the_column_naming_the_parent_is_shown_read_only() -> None:
    html = _investigation_form()

    heading = re.search(r'id="inline-table-studies".*?</thead>', html, re.DOTALL)
    assert heading, "no studies table"
    assert 'data-col="investigation_id"' in heading.group(0)
    assert '<td class="readonly-cell" data-col="investigation_id"' in html
    assert not re.search(
        r'<td class="editable-cell[^"]*" data-col="investigation_id"', html
    )
    assert 'name="investigation_id"' not in html.split('id="inline-table-studies"')[1]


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
