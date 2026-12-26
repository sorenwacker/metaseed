"""Making an exported sheet readable to the person who has to fill it in.

A metadata sheet is not a data dump: someone reads every column heading and
decides what belongs under it. Exported plain, the headings are truncated
machine names in a grid that scrolls away from them, and what each field means
lives in a specification the person filling the sheet has never opened.

So: the heading row and the identifier column stay on screen, headings are
legible and marked by whether they are required, each carries its description
from the specification as a comment, columns are wide enough to read, long
values wrap instead of running under the next cell, and alternate rows are
tinted so the eye holds its line across a wide sheet.

Nothing here changes a value. The import reads row 1 as the heading and every
row below as data, which is why descriptions are comments rather than a second
row — a sheet that documents itself must not become a sheet that imports its own
documentation.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from metaseed.specs.heading_note import (
    BELONGS_TO,
    BELONGS_TO_TYPE,
    NOTE_WIDTH,
    heading_note,
    note_height,
)

if TYPE_CHECKING:
    from openpyxl.worksheet.worksheet import Worksheet

#: The palette the application uses, so an exported sheet is recognisably from
#: the same tool rather than Excel's defaults.
HEADER_FILL = PatternFill("solid", fgColor="1A3A2F")
REQUIRED_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
OPTIONAL_FONT = Font(name="Calibri", size=11, bold=False, color="E8EFE9")
HEADER_HEIGHT = 34

#: Column width bounds. Narrow enough that a sheet of them still fits a screen,
#: wide enough that a heading is not cut off mid-word.
MIN_WIDTH = 12
MAX_WIDTH = 42

#: Each entity sheet is a real Excel table, not a range that has been painted
#: to look like one. A table bands its rows itself, and — the reason it is worth
#: it — a row typed directly beneath one is absorbed into it, inheriting the
#: banding *and* the column's data validation. Painted banding stops where the
#: data stopped, and the dropdown on an added row would have to be guessed at by
#: covering thousands of empty rows in advance.
TABLE_STYLE = TableStyleInfo(
    name="TableStyleLight21",  # the green family, closest to the app's palette
    showRowStripes=True,
    showColumnStripes=False,
    showFirstColumn=False,
    showLastColumn=False,
)

#: The structural column is not metadata and nobody should be inventing values
#: for it: it is written by the export and read back by the import. It stays
#: visible because a row added in Excel has no other way to say which parent it
#: belongs to — and its dropdown lists exactly the parents that exist.
SYSTEM_FILL = PatternFill("solid", fgColor="ECEFE9")
SYSTEM_HEADER_FONT = Font(name="Calibri", size=11, italic=True, color="C9D3C6")
SYSTEM_FONT = Font(name="Calibri", size=11, italic=True, color="6B7A70")
SYSTEM_COLUMNS = frozenset({BELONGS_TO_TYPE, BELONGS_TO})

#: The note heading a parent link's column (#879).
PARENT_LINK_NOTE = (
    "Set from Belongs to: the import replaces an edited value with the "
    "identifier of the record the row belongs to."
)


def parent_link_note(under: Sequence[str] | None = None) -> str:
    """The note heading a parent link's column.

    Args:
        under: The holder types the column is the parent link under, when it
            is not that under every type the sheet's rows can belong to; in
            the other rows it is an ordinary value (#878).

    Returns:
        :data:`PARENT_LINK_NOTE`, or the same said of the rows that belong to
        ``under`` only.
    """
    if not under:
        return PARENT_LINK_NOTE
    return (
        f"Set from Belongs to in a row that belongs to {' or '.join(under)}: "
        "the import replaces an edited value with the identifier of the record "
        "the row belongs to. In the other rows the value is typed."
    )


@dataclass(frozen=True)
class ParentLinks:
    """Where a sheet's parent links are set from **Belongs to** (#879, #878).

    A field is the parent link of a row under one holder type and an ordinary
    value under another, so it is greyed row by row, not down its column.

    Attributes:
        notes: Each column that is a parent link in some row, and its note.
        rows: For each data row, in the order written, the columns that are
            its parent links.
        blank: The columns greyed in an empty row: parent links under every
            holder type.
    """

    notes: Mapping[str, str] = field(default_factory=dict)
    rows: Sequence[Collection[str]] = ()
    blank: Collection[str] = ()


#: One empty row is kept inside the table when an entity has no data: a table
#: cannot be a header alone, and it gives the person a row to type into that is
#: already part of the table.
EMPTY_TABLE_ROWS = 1

#: Excel's limits on the message shown while a cell is selected.
PROMPT_LIMIT = 255
PROMPT_TITLE_LIMIT = 32
_SHORTENED = " ... (hover for the full note)"


def heading_prompt(column: str, note: str) -> DataValidation:
    """The note shown while the heading cell is selected.

    A comment opens only while the pointer rests on its cell, which in a table
    heading is a strip beside the filter button. An input message opens on
    selecting the cell. Excel caps it at 255 characters, so a longer note is
    cut at a word and points to the comment, which holds it whole.
    """
    text = note
    if len(text) > PROMPT_LIMIT:
        text = text[: PROMPT_LIMIT - len(_SHORTENED)].rsplit(" ", 1)[0] + _SHORTENED
    return DataValidation(
        showInputMessage=True,
        promptTitle=column[:PROMPT_TITLE_LIMIT],
        prompt=text,
    )


def style_sheet(
    ws: Worksheet,
    columns: list[str],
    fields: dict[str, Any],
    row_count: int,
    rules: Sequence[Any] = (),
    parent_links: ParentLinks | None = None,
) -> None:
    """Lay out one entity sheet: headings, widths, wrapping, frozen panes.

    Args:
        ws: The worksheet holding this entity's rows.
        columns: Column names in the order they were written.
        fields: Column name -> its :class:`FieldSpec`, where the specification
            knows the column. ``_parent`` and unknown columns simply get no
            description.
        row_count: How many data rows were written, for sizing the columns to
            what is actually in them.
        rules: The profile's validation rules that apply to this entity, for
            the constraints and rule descriptions in each heading's note.
        parent_links: Where the rows' parent links are, set from **Belongs
            to** on import (#879): greyed like the structural columns in the
            rows they link, their notes saying so.
    """
    links = parent_links or ParentLinks()
    for index, column in enumerate(columns, start=1):
        letter = get_column_letter(index)
        field = fields.get(column)
        cell = ws.cell(row=1, column=index)

        required = bool(getattr(field, "required", False))
        if column in SYSTEM_COLUMNS or column in links.notes:
            cell.font = SYSTEM_HEADER_FONT
        else:
            cell.font = REQUIRED_FONT if required else OPTIONAL_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        note = heading_note(column, field, rules)
        if column in links.notes:
            note = "\n\n".join(filter(None, [links.notes[column], note]))
        if note:
            # A comment, not a second row: the import reads everything below the
            # heading as data.
            cell.comment = Comment(
                note, "metaseed", width=NOTE_WIDTH, height=note_height(note)
            )
            prompt = heading_prompt(column, note)
            ws.add_data_validation(prompt)
            prompt.add(cell.coordinate)

        ws.column_dimensions[letter].width = _width(ws, index, column, row_count)

    ws.row_dimensions[1].height = HEADER_HEIGHT

    # Row 1 and the first column stay put: the first column carries the
    # identifier, without which a row scrolled sideways cannot be placed.
    ws.freeze_panes = "B2"

    last_row = max(row_count + 1, 1 + EMPTY_TABLE_ROWS)
    for row in ws.iter_rows(min_row=2, max_row=last_row, max_col=len(columns)):
        offset = row[0].row - 2
        linked = links.rows[offset] if offset < len(links.rows) else links.blank
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            column = columns[cell.column - 1]
            if column in SYSTEM_COLUMNS or column in linked:
                # Set apart from the metadata: this is structure, not something
                # observed or measured. A fill here beats the table's banding,
                # which is the intent.
                cell.fill = SYSTEM_FILL
                cell.font = SYSTEM_FONT

    _make_table(ws, columns, last_row)


def _width(ws: Worksheet, index: int, column: str, row_count: int) -> float:
    """A column wide enough for its heading and its values, within reason.

    Sized from what the sheet actually holds rather than a fixed guess: a column
    of dates and a column of abstracts do not want the same width, and a
    heading that is cut off is a question nobody can answer.
    """
    widest = len(column)
    for row in range(2, min(row_count, 200) + 2):
        value = ws.cell(row=row, column=index).value
        if value:
            # Wrapped text needs the width of its longest word, not its whole
            # length: the rest folds onto the next line. A whitespace-only cell
            # has no words, and max() of nothing took the whole export down.
            words = str(value).split()
            if not words:
                continue
            widest = max(widest, min(len(str(value)), max(len(w) for w in words)))
    return max(MIN_WIDTH, min(MAX_WIDTH, widest + 3))


def _make_table(ws: Worksheet, columns: list[str], last_row: int) -> None:
    """Turn the written range into an Excel table.

    The name has to be unique in the workbook and cannot contain spaces, so it
    is derived from the sheet rather than the entity's display name.
    """
    last_letter = get_column_letter(len(columns))
    table = Table(
        displayName=f"tbl_{ws.title.replace(' ', '_')}",
        ref=f"A1:{last_letter}{last_row}",
    )
    table.tableStyleInfo = TABLE_STYLE
    ws.add_table(table)
