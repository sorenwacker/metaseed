"""How a list of plain values is written in one cell.

A cell of a table in the web interface and a cell of the Excel workbook hold
one line of text, so a field holding several plain values, such as a sample's
*Input*, holds them separated by commas (docs/specification/system-specification.md,
*Saving rows in the web interface*). The tables and the workbook read and write
such a cell here, so a list written by one reads back the same in the other.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.specs.schema import PRIMITIVE_TYPES

if TYPE_CHECKING:
    from collections.abc import Iterable


def join_list(values: Iterable[Any]) -> str:
    """The cell text of a list: its values separated by commas.

    An empty value (``None``, ``""``) is left out; ``0`` and ``False`` are values.
    """
    return ", ".join(str(v) for v in values if v is not None and v != "")


def split_list(text: str) -> list[str]:
    """The values a cell's text holds: split at commas, blanks left out."""
    return [part.strip() for part in text.split(",") if part.strip()]


def holds_plain_list(field_type: str, items: str | None) -> bool:
    """Whether a field of ``field_type`` with ``items`` holds a list of plain values."""
    return field_type == "list" and items in PRIMITIVE_TYPES
