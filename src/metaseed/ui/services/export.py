"""Excel export of the dataset open in the web interface's session.

The workbook itself is built in the core, :mod:`metaseed.workbook.export`, from
the facade holding a dataset; this module reads the session for it.
``build_workbook_from_facade`` is imported from here by metaseed-hub
(``tests/hub_contract.py``), so it stays importable at this path.
"""

from __future__ import annotations

from io import BytesIO
from typing import TYPE_CHECKING

from metaseed.workbook.export import build_workbook_from_facade, workbook_bytes

if TYPE_CHECKING:
    from openpyxl import Workbook

    from metaseed.session.state import AppState

__all__ = [
    "build_workbook",
    "build_workbook_from_facade",
    "export_to_bytes",
]


def build_workbook(state: AppState) -> Workbook:
    """Build the workbook for the dataset in ``state``."""
    return build_workbook_from_facade(state.get_or_create_facade())


def export_to_bytes(state: AppState) -> BytesIO:
    """The workbook file of the dataset open in ``state``."""
    return BytesIO(workbook_bytes(state.get_or_create_facade()))
