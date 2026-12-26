"""The workbook greys a parent link only in the rows it is the parent link of (#878).

A MIAPPE Person is a contact under the Investigation, whose ``investigation_id``
is then set from Belongs to, or personnel under a Study, whose ``study_id`` is.
Greyed down the whole column, each field read *set from Belongs to* in the rows
where it is a value to type.
"""

from __future__ import annotations

from metaseed import MetaseedClient
from metaseed.workbook.export import build_workbook_from_facade
from metaseed.workbook.sheet_style import SYSTEM_FILL


def _greyed(sheet, record: str) -> set[str]:
    """The columns greyed in ``record``'s row."""
    header = [cell.value for cell in sheet[1]]
    row = next(r for r in sheet.iter_rows(min_row=2) if r[0].value == record)
    return {
        header[cell.column - 1]
        for cell in row
        if cell.fill.fgColor.rgb == SYSTEM_FILL.fgColor.rgb
        and header[cell.column - 1] in ("investigation_id", "study_id")
    }


def test_each_row_greys_the_link_to_what_holds_it() -> None:
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity(
        "Investigation", {"unique_id": "INV-1"}, skip_validation=True
    )
    study = client.create_entity(
        "Study", {"unique_id": "STU-1"}, parent_id=inv.id, skip_validation=True
    )
    client.create_entity(
        "Person",
        {"name": "Contact Example", "email": "contact@example.org"},
        parent_id=inv.id,
        parent_field="contacts",
        skip_validation=True,
    )
    client.create_entity(
        "Person",
        {"name": "Staff Example", "email": "staff@example.org"},
        parent_id=study.id,
        parent_field="persons",
        skip_validation=True,
    )

    sheet = build_workbook_from_facade(client._graph)["Person"]

    assert _greyed(sheet, "Contact Example") == {"investigation_id"}
    assert _greyed(sheet, "Staff Example") == {"study_id"}
