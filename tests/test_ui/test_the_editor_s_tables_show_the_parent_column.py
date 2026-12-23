"""metaseed's editor shows what the shared table builder gives it (ADR 013, hub #397).

The column naming the parent is shown read-only, as in metaseed-hub; metaseed's
editor used to leave it out. A label's note lists the profile's rules for a
profile loaded by name, which ``facade.profile_spec`` (``None`` there) left out.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _investigation_form() -> str:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    root = next(n for n in state.nodes_by_id.values() if not n.parent_id)
    return client.get(f"/form/{root.entity_type}/{root.id}").text


def test_the_column_naming_the_parent_is_shown_read_only() -> None:
    html = _investigation_form()

    heading = re.search(r'id="inline-table-studies".*?</thead>', html, re.DOTALL)
    assert heading, "no studies table"
    assert 'data-col="investigation_id"' in heading.group(0)
    cell = re.search(
        r'<td class="editable-cell readonly-cell" data-col="investigation_id"', html
    )
    assert cell, "the investigation_id cell is not read-only"


def test_a_label_note_lists_the_profiles_rules() -> None:
    html = _investigation_form()

    assert "Rules: Unique IDs must contain no whitespace" in html
