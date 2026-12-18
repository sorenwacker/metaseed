"""A row added to a nested table names its parent at any depth (review finding 50).

``add_table_row`` read the parent row from the open record's rows
(``current_nested_items``), where only a row one level down lives. A row two
levels down lives in the rows of the form above it, as the nested save already
knew; there the lookup found nothing, so the new row's parent reference (a
Sample's ``observation_unit_id``) was left empty and the link was lost on save.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def test_a_row_two_levels_down_names_its_parent() -> None:
    state = AppState(profile="miappe", version="1.2")
    web = TestClient(create_app(state))
    opened = web.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "test-INV", "title": "t"},
    )
    assert opened.status_code == 200
    state.current_nested_items["studies"] = [
        {
            "unique_id": "test-STU",
            "title": "test study",
            "observation_units": [{"unique_id": "test-OU"}],
        }
    ]
    assert web.get("/nested/Investigation/studies/0").status_code == 200
    assert web.get("/nested/Study/observation_units/0").status_code == 200
    assert [c.entity_type for c in state.nested_edit_stack] == [
        "Study",
        "ObservationUnit",
    ]

    assert web.post("/table/ObservationUnit/samples/row").status_code == 200

    (sample,) = state.nested_edit_stack[-1].nested_items["samples"]
    assert sample["observation_unit_id"] == "test-OU"


def test_a_row_one_level_down_still_names_its_parent() -> None:
    state = AppState(profile="miappe", version="1.2")
    web = TestClient(create_app(state))
    web.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "test-INV", "title": "t"},
    )
    state.current_nested_items["studies"] = [
        {"unique_id": "test-STU", "title": "test study"}
    ]
    assert web.get("/nested/Investigation/studies/0").status_code == 200

    assert web.post("/table/Study/observation_units/row").status_code == 200

    (unit,) = state.nested_edit_stack[-1].nested_items["observation_units"]
    assert unit["study_id"] == "test-STU"


def test_the_row_a_nested_form_edits_is_read_in_one_place() -> None:
    """``nested_row`` is where a context's ``row_idx`` picks a row.

    Three readers resolved it themselves and one got it wrong. The reload
    reconciliation is the exception: it reads the rows from before a reload,
    which is the point of it.
    """
    import ast
    from pathlib import Path

    ui = Path(__file__).resolve().parents[2] / "src" / "metaseed" / "ui"
    allowed = {"helpers/table_helpers.py", "helpers/entity_helpers.py"}
    offenders = [
        f"{path.relative_to(ui).as_posix()}:{node.lineno}"
        for path in sorted(ui.rglob("*.py"))
        if path.relative_to(ui).as_posix() not in allowed
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Subscript)
        and isinstance(node.slice, ast.Attribute)
        and node.slice.attr == "row_idx"
    ]
    assert not offenders, f"rows indexed by row_idx outside nested_row: {offenders}"
