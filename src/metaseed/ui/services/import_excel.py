"""The workbook reader's import path for metaseed-hub (#791).

The reader lives in :mod:`metaseed.workbook.reader`, next to the writer. The
hub imports ``workbook_to_payload`` from this module (``tests/hub_contract.py``)
against a released metaseed, so this path re-exports it until the hub imports
it from the core.
"""

from __future__ import annotations

from metaseed.workbook.reader import workbook_to_payload

__all__ = ["workbook_to_payload"]
