"""Deleting a table row renumbers the rows after it in the page too (261229).

The server renumbered the rows after a delete, but the page only removed the
deleted row: the rows after it kept their old numbers, so deleting one of them
next reached its neighbour or nothing, and a row the person had deleted stayed
in the dataset. The delete now answers with the rows rendered again.
See docs/architecture/ui-helpers.md, *Related Entities*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app

_HEADERS = {"HX-Target": "inline-table-body-events"}


def _row_numbers(html: str) -> dict[str, int]:
    """The number each row of ``html`` carries, by its identifier cell."""
    numbers = {}
    for number, row in re.findall(
        r'<tr id="row-events-(\d+)"(.*?)</tr>', html, flags=re.DOTALL
    ):
        if name := re.search(r"ROW-\d", row):
            numbers[name[0]] = int(number)
    return numbers


def test_the_row_deleted_next_is_the_one_whose_button_was_pressed() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    study = next(n for n in state.nodes_by_id.values() if n.entity_type == "Study")
    client.get(f"/form/Study/{study.id}")
    items = state.current_nested_items["events"]
    added = []
    for name in ("ROW-0", "ROW-1", "ROW-2"):
        row = client.post("/table/Study/events/row", headers=_HEADERS).text
        number = int(re.search(r'data-idx="(\d+)"', row).group(1))
        items[number]["unique_id"] = name
        added.append(number)

    page = client.delete(f"/table/Study/events/row/{added[0]}", headers=_HEADERS).text
    client.delete(
        f"/table/Study/events/row/{_row_numbers(page)['ROW-2']}", headers=_HEADERS
    )

    assert [item.get("unique_id") for item in items[added[0] :]] == ["ROW-1"]
