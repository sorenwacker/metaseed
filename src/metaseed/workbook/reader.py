"""Excel import: the reverse of the Excel export, in the core next to it.

Reads a workbook shaped the way :mod:`metaseed.workbook.export` writes one —
one sheet per entity type, a header row of field names, every cell text — back
into the dataset payload :func:`metaseed.session.datasets.import_payload` loads, so
Excel and JSON imports share one loading path.

The tree comes from the **Belongs to type** and **Belongs to** columns the
export writes (:mod:`metaseed.workbook.belongs_to`): no profile declares
a field naming its parent, so without them the linkage would not survive the round
trip. A sheet without the type column is read in an earlier layout: **Belongs
to** holding ``Type: identifier``, or ``_parent`` holding the identifier alone.

Nested list fields (a parent's embedded children) are skipped on import: the
children arrive as rows on their own sheet, and the export flattens the list to
a count that means nothing on the way back.

A workbook written for someone to fill in carries ``<unique_id>``-style prompts
where the values belong. Those are skipped too: storing the prompt would leave a
Study titled ``<title>``, which is worse than one with no title because nothing
downstream can tell it is missing.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass, field
from io import BytesIO
from typing import TYPE_CHECKING, Any

from openpyxl import load_workbook

from metaseed.specs.heading_note import BELONGS_TO, BELONGS_TO_TYPE
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import FieldType
from metaseed.specs.taxon import is_taxon_field, taxon_term
from metaseed.workbook.belongs_to import (
    LEGACY_PARENT,
    PARENTS_SHEET,
    parse_joined,
    resolve,
)
from metaseed.workbook.controlled_terms import TERMS_SHEET
from metaseed.workbook.export import FORMULA_TRIGGERS
from metaseed.workbook.instructions import INSTRUCTIONS_SHEET

#: The export's own sheets, which are no entity of any profile.
OWN_SHEETS = frozenset({INSTRUCTIONS_SHEET, TERMS_SHEET, PARENTS_SHEET})

if TYPE_CHECKING:
    from metaseed.facade import ProfileFacade


def _is_placeholder(value: str) -> bool:
    """Whether a cell holds a template's prompt rather than a value.

    The brackets have to wrap the whole cell and nothing else inside may be
    bracketed, so ``<title>`` is a prompt while markup like ``<em>x</em>`` and
    prose like ``a < b`` remain data.

    Args:
        value: The cell's text.

    Returns:
        True if the cell is a prompt and should not be stored.
    """
    text = value.strip()
    return (
        text[1:-1] != ""
        and text.startswith("<")
        and text.endswith(">")
        and "<" not in text[1:-1]
        and ">" not in text[1:-1]
    )


def _boolean(value: str) -> bool:
    """Read the text the export writes for a boolean, or Excel's own spelling."""
    lowered = value.strip().lower()
    if lowered in {"true", "yes", "1"}:
        return True
    if lowered in {"false", "no", "0"}:
        return False
    raise ValueError(value)


#: How the text of a cell becomes the type its field declares.
_CONVERTERS: dict[FieldType, Callable[[str], Any]] = {
    FieldType.INTEGER: lambda v: int(v.strip()),
    FieldType.FLOAT: lambda v: float(v.strip()),
    FieldType.BOOLEAN: _boolean,
    FieldType.DATE: lambda v: dt.date.fromisoformat(v.strip()[:10]),
    FieldType.DATETIME: lambda v: dt.datetime.fromisoformat(v.strip()),
}


def _as_declared(value: str, spec_field: Any) -> Any:
    """The cell's text as its field's declared type, or the text when it does not convert.

    Keeping the text leaves what the person wrote for validation to report,
    rather than discarding it to satisfy the type.
    """
    if spec_field is not None and is_taxon_field(spec_field):
        # Stored as the term the lookup writes; see metaseed.specs.taxon.
        return taxon_term(value) or value
    convert = _CONVERTERS.get(spec_field.type) if spec_field is not None else None
    if convert is None:
        return value
    try:
        return convert(value)
    except ValueError:
        return value


def _unescape_formula(value: str) -> str:
    """Reverse the export's formula neutralisation.

    The export prefixes formula-triggering cells with a quote so Excel shows
    them as text; importing must give back the original value or a round trip
    changes the data.
    """
    if (
        value.startswith("'")
        and len(value) > 1
        and value[1:].startswith(FORMULA_TRIGGERS)
    ):
        return value[1:]
    return value


@dataclass
class _Reading:
    """The rows read so far, and what is wrong with them.

    Every row naming its parent is checked once all sheets are read, so a
    parent may stand on a later sheet than its child.
    """

    facade: Any
    entities: list[dict[str, Any]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    #: (entity type, identifier) of every row read.
    identifiers: set[tuple[str, str]] = field(default_factory=set)
    #: (sheet, row number, cell text, parent type, parent identifier).
    placed: list[tuple[str, int, str, str, str]] = field(default_factory=list)

    def read_sheet(self, entity_type: str, sheet: Any, fields: dict[str, Any]) -> None:
        """Read every row of one entity type's sheet."""
        nested = {n for n, f in fields.items() if f.is_nested()}
        scalar_lists = {
            n for n, f in fields.items() if f.type == FieldType.LIST and n not in nested
        }
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            return
        columns = [str(c) if c is not None else "" for c in header]
        identifier_field = getattr(
            self.facade.get_helper(entity_type), "identifier_field", None
        )
        # The heading row, not the cell text, says how Belongs to is read, so an
        # identifier containing ": " is never split.
        joined = BELONGS_TO_TYPE not in columns
        for row_number, row in enumerate(rows, start=2):
            data: dict[str, Any] = {"_type": entity_type}
            belongs_to = {BELONGS_TO_TYPE: "", BELONGS_TO: ""}
            for column, cell in zip(columns, row, strict=False):
                if cell is None or cell == "" or not column:
                    continue
                value = _unescape_formula(str(cell))
                if _is_placeholder(value):
                    # An unedited template row leaves `data` at just its
                    # `_type`, which the row-level check below drops.
                    continue
                if column in belongs_to:
                    belongs_to[column] = value
                elif column == LEGACY_PARENT:
                    data["_parent_unique_id"] = value
                elif column in scalar_lists:
                    data[column] = [v.strip() for v in value.split(",") if v.strip()]
                elif column not in nested:
                    data[column] = _as_declared(value, fields.get(column))
            if any(belongs_to.values()):
                self._place(data, entity_type, row_number, joined, belongs_to)
            if len(data) > 1:  # a row of empties is not an entity
                self.entities.append(data)
                if identifier_field and data.get(identifier_field):
                    self.identifiers.add((entity_type, str(data[identifier_field])))

    def _place(
        self,
        data: dict[str, Any],
        entity_type: str,
        row_number: int,
        joined: bool,
        cells: dict[str, str],
    ) -> None:
        """Read a row's **Belongs to type** and **Belongs to** into its parent reference."""
        value = cells[BELONGS_TO]
        try:
            placement = (
                parse_joined(self.facade, entity_type, value)
                if joined
                else resolve(self.facade, entity_type, cells[BELONGS_TO_TYPE], value)
            )
        except ValueError as exc:
            self.problems.append(f"{entity_type} row {row_number}: {exc}")
            return
        data["_parent_unique_id"] = placement.identifier
        data["_parent_field"] = placement.field
        self.placed.append(
            (
                entity_type,
                row_number,
                value,
                placement.entity_type,
                placement.identifier,
            )
        )

    def entities_or_refusal(self) -> list[dict[str, Any]]:
        """The rows read, or a ``ValueError`` naming every row that cannot be placed.

        Whole or not at all: a partly placed import has to be repaired by
        comparing the dataset with the workbook.
        """
        for entity_type, row_number, value, parent_type, identifier in self.placed:
            if (parent_type, identifier) not in self.identifiers:
                self.problems.append(
                    f"{entity_type} row {row_number}: {BELONGS_TO} '{value}' names no "
                    f"{parent_type} with identifier {identifier} in this workbook"
                )
        if self.problems:
            raise ValueError(
                "Nothing was imported; fix these rows and import again:\n"
                + "\n".join(self.problems)
            )
        return self.entities


def workbook_to_payload(
    raw: bytes, *, profile: str, version: str, facade: ProfileFacade
) -> dict[str, Any]:
    """Parse an exported workbook back into a loadable dataset payload.

    Args:
        raw: The ``.xlsx`` file contents.
        profile: Profile the dataset belongs to (the workbook does not carry it).
        version: Profile version, for the same reason.
        facade: The profile facade, used to know each sheet's entity type and
            which columns are nested lists to skip.

    Returns:
        A payload for :func:`metaseed.session.datasets.import_payload`.

    Raises:
        ValueError: If the file is not a readable workbook, or it yields no row:
            either no sheet is named after an entity type of the profile (it was
            exported from a different profile) or the matching sheets hold no
            rows. Loading either would silently produce nothing.
    """
    try:
        workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError(f"Not a readable Excel workbook: {exc}") from exc

    # The spec says which columns are entity lists (skip: children arrive on
    # their own sheets) and which are scalar lists (split what export joined).
    spec = facade.profile_spec or SpecLoader().load_profile(version, profile)

    reading = _Reading(facade)
    # The export's own sheets are not entities; matching by entity name already
    # skips them, and naming the fact keeps it true if that changes.
    matched = [e for e in facade.entities if e in workbook.sheetnames]
    for entity_type in matched:
        fields = (
            {f.name: f for f in spec.entities[entity_type].fields}
            if entity_type in spec.entities
            else {}
        )
        reading.read_sheet(entity_type, workbook[entity_type], fields)
    entities = reading.entities_or_refusal()

    if not entities:
        raise ValueError(_nothing_to_import(profile, matched, workbook.sheetnames))

    return {"profile": profile, "version": version, "entities": entities}


def _nothing_to_import(profile: str, matched: list[str], sheets: list[str]) -> str:
    """Why an import found no row: empty sheets, another profile's workbook, or both.

    An empty result is never what an import meant, and the causes call for
    different repairs, so the message says what it found: which sheets of the
    profile it read and found empty, and which sheets belong to no entity of
    the profile. A workbook from another profile can share some sheet names
    with this one, so both parts can apply at once.
    """
    foreign = [s for s in sheets if s not in matched and s not in OWN_SHEETS]
    parts = []
    if matched:
        parts.append(
            f"The sheets matching the {profile} profile ({', '.join(matched)}) hold "
            "no rows: type each record into the first row below the headings."
        )
    if foreign:
        parts.append(
            f"The sheets {', '.join(foreign)} are no entity of the {profile} "
            "profile — was the workbook exported from a different profile?"
        )
    if not matched and not foreign:
        parts.append(f"The workbook holds no sheet of the {profile} profile.")
    return " ".join(parts)
