"""A row's own form stores a list of plain values as a list (#912).

The form draws such a field as a box holding one value per line. The entity
form stored the lines as a list, while a row's form, which read its values
through a copy of its own, stored the box's text as one string, and the model
then refused the row with *Input should be a valid list*. Both forms read a
submitted value through ``metaseed.forms.form_value``.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def test_a_study_row_stores_its_hierarchy_as_a_list() -> None:
    web = TestClient(
        create_app(AppState(profile="miappe", version="1.2")),
        base_url="http://localhost",
    )
    web.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "INV-1", "title": "T"},
    )
    rows = web.app.state.ui_state.current_nested_items
    rows["studies"] = [{"unique_id": "STU-1", "title": "S"}]
    web.get("/nested/Investigation/studies/0")

    saved = web.post(
        "/nested/Investigation/studies/0",
        data={
            "unique_id": "STU-1",
            "title": "S",
            "observation_unit_level_hierarchy": "block\nplot\n",
        },
    )

    assert saved.status_code == 200, saved.text[:200]
    study = web.app.state.ui_state.current_nested_items["studies"][0]
    assert study["observation_unit_level_hierarchy"] == ["block", "plot"]
