"""A record's parent link is shown read-only, marked (auto); a list reference is not one (#879).

A Study's form and its row in the Investigation's form showed
``investigation_id`` as a text box and saved what was typed. The Event table
greyed out ``observation_unit_ids``, a list naming the observation units an
event applies to, because it references the type the Event sits under.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.web.tables import table_columns


def _example() -> tuple[TestClient, AppState]:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    return client, state


def _input(html: str, name: str) -> str:
    match = re.search(rf'<input[^>]*name="{name}"[^>]*>', html)
    assert match, f"no input named {name}"
    return match.group(0)


def _shown_auto(html: str, name: str) -> bool:
    label = re.search(
        rf'<label class="form-label" for="field-{name}"[^>]*>[^<]*'
        rf'(<span[^>]*>\*</span>\s*)?<span class="auto-field">',
        html,
    )
    return label is not None and " readonly" in _input(html, name)


def test_a_studys_form_shows_its_investigation_as_auto() -> None:
    client, state = _example()
    study = next(n for n in state.nodes_by_id.values() if n.entity_type == "Study")

    html = client.get(f"/form/Study/{study.id}").text

    assert _shown_auto(html, "investigation_id")


def test_a_studys_row_form_shows_its_investigation_as_auto() -> None:
    client, state = _example()
    investigation = next(
        n for n in state.nodes_by_id.values() if n.entity_type == "Investigation"
    )
    client.get(f"/form/Investigation/{investigation.id}")

    html = client.get("/nested/Investigation/studies/0").text

    assert _shown_auto(html, "investigation_id")


def test_an_events_list_of_observation_units_stays_editable_in_its_table() -> None:
    _, state = _example()

    columns = table_columns(state.get_or_create_client(), "Event", "ObservationUnit")

    assert "observation_unit_ids" not in columns["parent_id_fields"]
