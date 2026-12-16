"""A containment column counts the children of its own field (finding 25).

The counts were keyed by (child type, parent identifier), so a record holding
one type in several fields showed the total of all of them in each column: a
Health-RI Dataset with one publisher and two creators showed 3 under both. And
a parent identifier alone could not tell an Investigation from a Study that
shares it.
"""

from __future__ import annotations

from typing import Any

from metaseed.api.client import MetaseedClient
from metaseed.workbook.export import build_workbook_from_facade


def _field(name: str, items: str | None = None) -> dict[str, Any]:
    if items:
        return {"name": name, "type": "list", "items": items, "description": "d"}
    return {"name": name, "type": "string", "description": "d"}


_SPEC = {
    "name": "test-counts",
    "version": "1.0",
    "root_entity": "Catalog",
    "entities": {
        "Catalog": {
            "fields": [
                _field("identifier"),
                _field("datasets", "Dataset"),
                _field("publisher", "Agent"),
            ]
        },
        "Dataset": {
            "fields": [
                _field("identifier"),
                _field("publisher", "Agent"),
                _field("creator", "Agent"),
            ]
        },
        "Agent": {"fields": [_field("name")]},
    },
}


def _cell(sheet: Any, column: str, row: int = 2) -> Any:
    headers = [c.value for c in sheet[1]]
    return sheet.cell(row=row, column=headers.index(column) + 1).value


def _workbook(document: dict[str, Any]) -> Any:
    facade = MetaseedClient.from_spec(_SPEC)._graph
    facade.load_nested(document, "Catalog")
    return build_workbook_from_facade(facade)


def test_each_field_counts_its_own_children() -> None:
    wb = _workbook(
        {
            "identifier": "CAT-1",
            "datasets": [
                {
                    "identifier": "DS-1",
                    "publisher": [{"name": "Example Lab"}],
                    "creator": [{"name": "A. Example"}, {"name": "B. Example"}],
                }
            ],
        }
    )

    assert _cell(wb["Dataset"], "publisher") == "1"
    assert _cell(wb["Dataset"], "creator") == "2"


def test_records_of_two_types_sharing_an_identifier_count_their_own() -> None:
    wb = _workbook(
        {
            "identifier": "X",
            "publisher": [{"name": "Catalog Publisher"}],
            "datasets": [
                {
                    "identifier": "X",
                    "publisher": [{"name": "P1"}, {"name": "P2"}],
                }
            ],
        }
    )

    assert _cell(wb["Catalog"], "publisher") == "1"
    assert _cell(wb["Dataset"], "publisher") == "2"
