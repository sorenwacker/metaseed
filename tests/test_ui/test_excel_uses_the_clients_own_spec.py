"""The workbook is built from the specification the client holds.

The export and the import each looked the specification up by name in a fresh
``SpecLoader``. A facade built from a supplied specification has no profile
file to find, so the lookup failed: the export fell back to a bare grid with no
heading notes and no dropdowns, and the import raised. Every specification the
hub stores is of that kind. See docs/architecture/excel-round-trip.md.
"""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

from metaseed.api import MetaseedClient
from metaseed.specs.loader import SpecLoader
from metaseed.workbook.export import build_workbook_from_client
from metaseed.workbook.reader import workbook_to_payload

_SRC = Path(__file__).parents[2] / "src" / "metaseed"

#: The web interface and the workbook package, where the reader now lives (#791).
SCANNED = (_SRC / "ui", _SRC / "workbook")

#: A by-name lookup of a specification with no ``profile_spec`` before it.
BY_NAME_ONLY = re.compile(r"(?<!or )SpecLoader\(\)\.load_profile\(")


def _client_over_an_unlisted_spec() -> MetaseedClient:
    """MIAPPE 1.1 under a name no installed profile has."""
    listed = SpecLoader().load_profile("1.1", "miappe")
    return MetaseedClient.from_spec(listed.model_copy(update={"name": "unlisted"}))


def _notes(workbook: object) -> int:
    return sum(
        1
        for sheet in workbook.worksheets  # type: ignore[attr-defined]
        for cell in sheet[1]
        if cell.comment
    )


def test_an_in_memory_spec_gets_the_notes_a_listed_one_gets() -> None:
    listed = build_workbook_from_client(MetaseedClient("miappe", "1.1"))
    unlisted = build_workbook_from_client(_client_over_an_unlisted_spec())

    assert _notes(unlisted) == _notes(listed)


def test_an_in_memory_spec_gets_its_dropdowns() -> None:
    listed = build_workbook_from_client(MetaseedClient("miappe", "1.1"))
    unlisted = build_workbook_from_client(_client_over_an_unlisted_spec())

    def dropdowns(workbook: object) -> int:
        return sum(
            len(sheet.data_validations.dataValidation)
            for sheet in workbook.worksheets  # type: ignore[attr-defined]
        )

    assert dropdowns(unlisted) == dropdowns(listed)


def test_a_workbook_of_an_in_memory_spec_imports() -> None:
    client = _client_over_an_unlisted_spec()
    workbook = build_workbook_from_client(client)
    sheet = workbook["Investigation"]
    headings = [cell.value for cell in sheet[1]]
    sheet.cell(row=2, column=headings.index("unique_id") + 1, value="INV-1")
    sheet.cell(row=2, column=headings.index("title") + 1, value="A trial")
    raw = BytesIO()
    workbook.save(raw)

    payload = workbook_to_payload(
        raw.getvalue(), profile=client.profile, version=client.version, client=client
    )

    assert [entity["unique_id"] for entity in payload["entities"]] == ["INV-1"]


def test_no_ui_or_workbook_module_looks_a_spec_up_by_name_alone() -> None:
    offenders = [
        f"{path.relative_to(_SRC)}:{number}"
        for root in SCANNED
        for path in sorted(root.rglob("*.py"))
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if BY_NAME_ONLY.search(line)
    ]

    assert offenders == []
