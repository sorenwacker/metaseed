"""The nested-list table is rendered from one context however it is reached (#822).

Save & Back from a nested form built a context of its own, without the column
metadata and the nested-edit context: the table it showed had plain text cells,
no required markers and a Back button to the root form even two levels down.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app

ROUTES = Path(__file__).resolve().parents[2] / "src" / "metaseed" / "ui" / "routes"
REQUIRED = '<span class="required">*</span>'


@pytest.fixture
def web() -> TestClient:
    client = TestClient(create_app(AppState(profile="miappe", version="1.2")))
    created = client.post(
        "/entity",
        data={"_entity_type": "Investigation", "unique_id": "INV-1", "title": "T"},
    )
    assert created.status_code == 200
    client.app.state.ui_state.current_nested_items["studies"] = [
        {
            "unique_id": "STU-1",
            "title": "S",
        }
    ]
    return client


def test_save_and_back_renders_the_table_the_table_view_renders(web) -> None:
    opened = web.get("/table/Investigation/studies").text
    web.get("/nested/Investigation/studies/0")

    back = web.post(
        "/nested/Investigation/studies/0", data={"_action": "back", "title": "S"}
    ).text

    assert opened.count(REQUIRED) > 0
    assert back.count(REQUIRED) == opened.count(REQUIRED)


def test_save_and_back_keeps_the_allowed_value_dropdown(web) -> None:
    """``Study.growth_facility_type`` has allowed values: a dropdown in the row."""
    dropdown = re.compile(r'<select[^>]*name="growth_facility_type"')
    assert dropdown.search(web.get("/table/Investigation/studies").text)
    web.get("/nested/Investigation/studies/0")

    back = web.post(
        "/nested/Investigation/studies/0", data={"_action": "back", "title": "S"}
    ).text

    assert dropdown.search(back)


def _own_contexts(path: Path) -> list[str]:
    """Renders of ``partials/table.html`` whose context is not ``table_context``."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call) or len(node.args) < 3:
            continue
        template = node.args[1]
        if not (
            isinstance(template, ast.Constant)
            and template.value == "partials/table.html"
        ):
            continue
        context = node.args[2]
        built = [
            value
            for key, value in (
                zip(context.keys, context.values, strict=True)
                if isinstance(context, ast.Dict)
                else [(None, context)]
            )
            if key is None
            and isinstance(value, ast.Call)
            and getattr(value.func, "id", None) == "table_context"
        ]
        if not built:
            found.append(f"{path.name}:{node.lineno}")
    return found


def test_every_route_renders_the_table_from_table_context() -> None:
    """Gate: a route that builds the table's context itself drifts from the rest."""
    offenders = [
        hit for path in sorted(ROUTES.rglob("*.py")) for hit in _own_contexts(path)
    ]
    assert offenders == []
