"""A table cell of a field with allowed values is a dropdown (#539).

The entity form offered ``FieldSpec.allowed_values()`` as a dropdown (#535);
the local tables still rendered every cell as a text box. MIAPPE 1.2's
``Study.growth_facility_type`` allows field, greenhouse, growth chamber, ...;
its Study rows are a table on the Investigation. See
docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app

COLUMN = "growth_facility_type"
ALLOWED = ["field", "greenhouse", "growth chamber", "phytotron"]


def _select(html: str, testid_prefix: str, row: int) -> str:
    """The <select> rendered for the column's cell in one row."""
    match = re.search(
        rf'<select[^>]*data-testid="{testid_prefix}{row}-{COLUMN}"[^>]*>(.*?)</select>',
        html,
        re.DOTALL,
    )
    assert match, f"row {row}: the {COLUMN} cell is not a dropdown"
    return match.group(1)


def _options(select: str) -> list[tuple[str, bool, str]]:
    return [
        (value, bool(selected), label.strip())
        for value, selected, label in re.findall(
            r'<option value="([^"]*)"( selected)?>([^<]*)</option>', select
        )
    ]


def _inline_table() -> str:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    root = next(n for n in state.nodes_by_id.values() if not n.parent_id)
    return client.get(f"/form/{root.entity_type}/{root.id}").text


def _full_table(values: list[str]) -> str:
    state = AppState(profile="miappe", version="1.2")
    client = TestClient(create_app(state))
    client.post(
        "/entity",
        data={
            "_entity_type": "Investigation",
            "unique_id": "INV-001",
            "title": "Test Investigation",
        },
    )
    state.current_nested_items["studies"] = [
        {"unique_id": f"STUDY-{i}", "title": f"Test Study {i}", COLUMN: value}
        for i, value in enumerate(values)
    ]
    response = client.get("/table/Investigation/studies")
    assert response.status_code == 200, response.text
    return response.text


def test_an_inline_table_cell_offers_the_allowed_values() -> None:
    options = _options(_select(_inline_table(), "inline-cell-studies-", 0))

    assert options[0] == ("", False, "")
    assert [value for value, _, _ in options[1:]][: len(ALLOWED)] == ALLOWED
    assert [value for value, selected, _ in options if selected] == ["field"]


def test_a_table_cell_offers_the_allowed_values_with_the_stored_one_chosen() -> None:
    options = _options(_select(_full_table(["greenhouse"]), "cell-", 0))

    assert options[0] == ("", False, "")
    assert [value for value, selected, _ in options if selected] == ["greenhouse"]
    assert {value for value, _, _ in options} >= set(ALLOWED)


def test_a_stored_value_outside_the_list_is_kept_and_marked() -> None:
    options = _options(_select(_full_table(["rooftop"]), "cell-", 0))

    assert ("rooftop", True, "rooftop (not allowed)") in options


def test_a_column_without_allowed_values_is_still_a_text_box() -> None:
    html = _full_table(["field"])

    assert re.search(
        r'<input type="text"[^>]*data-testid="cell-0-title"', html, re.DOTALL
    )


#: REMBI 1.5's ``Link.link_type`` suggests these (#776); the example's own
#: value, ``analysis code``, is not among them and stays valid.
SUGGESTED_LINK_TYPES = [
    "repository",
    "protocol",
    "related dataset",
    "software",
    "other",
]


def _suggestions(html: str, testid: str) -> list[str]:
    """The suggestions listed beside the text cell ``testid``."""
    cell = re.search(rf'<input[^>]*data-testid="{testid}"[^>]*>', html, re.DOTALL)
    assert cell, f"{testid} is not a text box"
    listed = re.search(r'list="([^"]+)"', cell.group(0))
    assert listed, f"{testid} lists no suggestions"
    datalist = re.search(
        rf'<datalist id="{listed.group(1)}">(.*?)</datalist>', html, re.DOTALL
    )
    assert datalist
    return re.findall(r'<option value="([^"]*)"', datalist.group(1))


def test_a_cell_of_suggested_values_is_a_text_box_that_lists_them() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/rembi/1.5")
    root = next(n for n in state.nodes_by_id.values() if not n.parent_id)
    html = client.get(f"/form/{root.entity_type}/{root.id}").text

    testid = "inline-cell-links-0-link_type"
    assert _suggestions(html, testid) == SUGGESTED_LINK_TYPES
    assert re.search(
        rf'value="analysis code"[^>]*data-testid="{testid}"', html, re.DOTALL
    )
