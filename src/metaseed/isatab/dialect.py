"""The one tab-delimited dialect every ISA-Tab file is written and read in.

ISA-Tab separates cells by a tab and rows by a line break, and allows a value
in double quotes, a quote inside doubled. Python's ``csv`` with that delimiter
and quote character does both directions; written with minimal quoting, a
value is quoted only when it holds a tab, a line break or a quote (#764).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

TAB = "\t"


def write_table(rows: Iterable[Sequence[Any]]) -> str:
    """Rows of cells as ISA-Tab text, each row ending in a line break.

    Args:
        rows: Each row's cells; a ``None`` cell is written empty.

    Returns:
        The text, quoted where a cell holds a tab, a line break or a quote.
    """
    buffer = io.StringIO()
    writer = csv.writer(
        buffer,
        delimiter=TAB,
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\n",
    )
    writer.writerows(["" if cell is None else cell for cell in row] for row in rows)
    return buffer.getvalue()


def read_table(text: str) -> list[list[str]]:
    """ISA-Tab text as rows of cells, quotes removed.

    A quoted cell may hold a tab or a line break. Blank rows are skipped and
    each cell is stripped of surrounding whitespace, as ISA-Tab readers do.

    Args:
        text: The full text of one ISA-Tab file.

    Returns:
        One list of cells per non-blank row.
    """
    reader = csv.reader(io.StringIO(text), delimiter=TAB, quotechar='"')
    rows = [[cell.strip() for cell in row] for row in reader]
    return [row for row in rows if any(row)]
