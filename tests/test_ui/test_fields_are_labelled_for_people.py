"""A field is labelled for people: its profile's label, else its name in words (261229).

The form printed the machine name (``unique_id``) while the entity tables
title-cased it (``Unique Id``), and neither used the label a profile can give a
field, which the Spec Builder edits and LinkML carries as a slot ``title``.
See docs/getting-started/quickstart.md, *Web UI*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.api.schema import FieldInfo
from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def test_a_label_wins_and_a_name_is_written_as_words() -> None:
    named = FieldInfo(name="unique_id", type="string", required=True)
    labelled = FieldInfo(
        name="collection_date", type="date", required=False, label="Date collected"
    )

    assert named.display_label == "Unique id"
    assert labelled.display_label == "Date collected"


def test_the_form_and_its_tables_use_the_same_labels() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    root = next(n for n in state.nodes_by_id.values() if not n.parent_id)
    page = client.get(f"/form/{root.entity_type}/{root.id}").text

    label = re.search(
        r'<label class="form-label" for="field-unique_id"[^>]*>\s*([^<]+)', page
    )
    assert label is not None and label.group(1).strip() == "Unique id"
    headings = [
        h.strip() for h in re.findall(r'<th data-col="unique_id"[^>]*>\s*([^<]+)', page)
    ]
    assert headings and set(headings) == {"Unique id"}
