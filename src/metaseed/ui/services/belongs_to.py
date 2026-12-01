"""The workbook's **Belongs to type** and **Belongs to** columns: where a row sits.

A row names the record that holds it by two cells: the record's entity type,
for example ``Study`` (``Type.field`` when that type holds the row's entity type
in more than one field), and its identifier alone, for example ``STU-1``. The
identifier stands alone so that the column joins with the holding sheet's
identifier column; the type has a column of its own because an identifier
alone cannot tell an investigation's contact from a study's person.

The export writes both for every stored row, the dropdowns list every type and
every record that may hold a new one, and the import reads them back into
``_parent_unique_id`` and ``_parent_field``. Two earlier layouts still import:
one **Belongs to** cell holding ``Type: identifier`` (0.67.0 until the type had
a column of its own) and ``_parent`` with the identifier alone. See
docs/architecture/excel-round-trip.md.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

if TYPE_CHECKING:
    from openpyxl import Workbook
    from openpyxl.worksheet.worksheet import Worksheet

#: The heading of the holding record's identifier.
BELONGS_TO = "Belongs to"

#: The heading of the holding record's entity type, written directly before it.
BELONGS_TO_TYPE = "Belongs to type"

#: The column workbooks exported before 0.67.0 carry: the parent's identifier.
LEGACY_PARENT = "_parent"

#: The hidden sheet listing, per entity type, every record that may hold a row.
PARENTS_SHEET = "metaseed parents"

#: Rows of each holder's sheet the dropdown reads, as the other dropdowns do.
PARENT_ROWS = 2000


class Holder(NamedTuple):
    """A field of one entity type that holds rows of another."""

    entity_type: str
    field: str


class Placement(NamedTuple):
    """Where a row goes: the holding record's type and identifier, and the field."""

    entity_type: str
    identifier: str
    field: str


def holders(facade: Any, child_type: str) -> list[Holder]:
    """Every field, of any entity type, that holds ``child_type``, in profile order."""
    found: list[Holder] = []
    for entity_type in getattr(facade, "entities", []) or []:
        helper = facade.get_helper(entity_type)
        for field, target in (getattr(helper, "child_fields", {}) or {}).items():
            if target == child_type:
                found.append(Holder(entity_type, field))
    return found


def _label(holder: Holder, all_holders: list[Holder]) -> str:
    """``Type``, or ``Type.field`` when that type holds the row in two fields."""
    same_type = [h for h in all_holders if h.entity_type == holder.entity_type]
    return (
        f"{holder.entity_type}.{holder.field}"
        if len(same_type) > 1
        else holder.entity_type
    )


def labels(facade: Any, child_type: str) -> list[str]:
    """What **Belongs to type** may hold for a row of ``child_type``, in profile order."""
    found = holders(facade, child_type)
    return list(dict.fromkeys(_label(h, found) for h in found))


def type_for(facade: Any, child_type: str, placement: Placement) -> str:
    """The **Belongs to type** text naming ``placement`` for a row of ``child_type``."""
    return _label(
        Holder(placement.entity_type, placement.field), holders(facade, child_type)
    )


def parse_joined(facade: Any, child_type: str, value: str) -> Placement:
    """Read a **Belongs to** cell of a workbook that has no **Belongs to type** column.

    Such a workbook was exported from 0.67.0 until the type had a column of its
    own, and holds ``Type: identifier`` in one cell.

    Raises:
        ValueError: As :func:`resolve` does, and when the value is not
            ``Type: identifier``.
    """
    label, sep, identifier = value.partition(": ")
    if not sep or not identifier.strip():
        allowed = labels(facade, child_type)
        raise ValueError(
            f"'{value}' is not 'Type: identifier'; write one of {', '.join(allowed)} "
            "followed by ': ' and the record's identifier"
        )
    return resolve(facade, child_type, label, identifier)


def resolve(facade: Any, child_type: str, label: str, identifier: str) -> Placement:
    """Read a row's **Belongs to type** and **Belongs to** cells.

    Args:
        facade: The dataset's profile facade.
        child_type: The entity type of the row's sheet.
        label: The **Belongs to type** text, ``Type`` or ``Type.field``; empty
            when the person left it so.
        identifier: The **Belongs to** text, the holding record's identifier.

    Returns:
        The holding record's type and identifier, and the holding field.

    Raises:
        ValueError: With what may be written, when the identifier is empty, the
            type is empty where more than one is possible, or the type does not
            hold the row, or holds it in more than one field without naming which.
    """
    identifier = identifier.strip()
    label = label.strip()
    candidates = holders(facade, child_type)
    allowed = labels(facade, child_type)
    if not identifier:
        raise ValueError(
            f"{BELONGS_TO_TYPE} is {label} but {BELONGS_TO} is empty; write the "
            f"identifier of the {label} that holds this {child_type}"
        )
    if not label:
        if len(allowed) != 1:
            raise ValueError(
                f"{BELONGS_TO_TYPE} is empty, and {identifier} could name a record of "
                f"more than one type; write one of {', '.join(allowed)}"
            )
        label = allowed[0]
    entity_type, _, field = label.partition(".")
    matching = [
        h
        for h in candidates
        if h.entity_type == entity_type and (not field or h.field == field)
    ]
    if not matching:
        raise ValueError(
            f"{label} does not hold {child_type}; write one of {', '.join(allowed)}"
        )
    if len(matching) > 1:
        raise ValueError(
            f"{entity_type} holds {child_type} in {', '.join(h.field for h in matching)}; "
            f"write which, as {entity_type}.<field>"
        )
    return Placement(entity_type, identifier, matching[0].field)


def apply_belongs_to_validation(
    wb: Workbook,
    facade: Any,
    sheets: dict[str, Worksheet],
    columns_by_entity: dict[str, list[str]],
) -> None:
    """Give every **Belongs to type** and **Belongs to** column its dropdown.

    The types are written into a hidden sheet as text. The identifiers are
    formulas over the holders' identifier columns, written next to them, so a
    parent row added in the same edit appears in its children's dropdown. A
    blank holder row yields a blank entry.
    """
    parents: Worksheet | None = None
    column = 0
    for child_type, columns in columns_by_entity.items():
        ws = sheets.get(child_type)
        if ws is None or BELONGS_TO not in columns:
            continue
        sources = []
        for holder in holders(facade, child_type):
            helper = facade.get_helper(holder.entity_type)
            identifier = getattr(helper, "identifier_field", None)
            holder_columns = columns_by_entity.get(holder.entity_type) or []
            if holder.entity_type in sheets and identifier in holder_columns:
                letter = get_column_letter(holder_columns.index(identifier) + 1)
                sources.append((sheets[holder.entity_type].title, letter))
        if not sources:
            continue
        if parents is None:
            parents = wb.create_sheet(PARENTS_SHEET)
            parents.sheet_state = "hidden"

        column += 1
        types_out = get_column_letter(column)
        parents.cell(row=1, column=column, value=f"{child_type} {BELONGS_TO_TYPE}")
        child_labels = labels(facade, child_type)
        for row, label in enumerate(child_labels, start=2):
            parents.cell(row=row, column=column, value=label)
        _add_dropdown(
            ws,
            columns.index(BELONGS_TO_TYPE) + 1,
            f"'{PARENTS_SHEET}'!${types_out}$2:${types_out}${len(child_labels) + 1}",
            BELONGS_TO_TYPE,
            f"The entity type of the record that holds this {child_type}.",
        )

        column += 1
        out = get_column_letter(column)
        parents.cell(row=1, column=column, value=f"{child_type} {BELONGS_TO}")
        row = 2
        # Unique (sheet, column) pairs: one type holding the row in two fields
        # reads the same identifiers once.
        for sheet, letter in dict.fromkeys(sources):
            for source_row in range(2, PARENT_ROWS + 2):
                cell = f"'{sheet}'!${letter}${source_row}"
                parents.cell(row=row, column=column, value=f'=IF({cell}="","",{cell})')
                row += 1
        _add_dropdown(
            ws,
            columns.index(BELONGS_TO) + 1,
            f"'{PARENTS_SHEET}'!${out}$2:${out}${row - 1}",
            BELONGS_TO,
            f"The identifier of the record that holds this {child_type}.",
        )


def _add_dropdown(
    ws: Worksheet, column: int, source: str, title: str, prompt: str
) -> None:
    """A warning dropdown over ``source`` on every data row of one column."""
    target = get_column_letter(column)
    validation = DataValidation(
        type="list",
        formula1=source,
        allow_blank=True,
        showErrorMessage=True,
        showInputMessage=True,
        errorStyle="warning",
        errorTitle=f"{title}: not in the list",
        error=(
            "Choose where this row belongs from the list. Continue anyway if that "
            "record is still to be added."
        ),
        promptTitle=title,
        prompt=prompt,
    )
    ws.add_data_validation(validation)
    validation.add(f"{target}2:{target}{PARENT_ROWS + 1}")
