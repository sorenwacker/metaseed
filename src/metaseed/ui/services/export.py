"""Excel export of the dataset open in the web interface's session.

The workbook itself is built in the core, :mod:`metaseed.workbook.export`, from
the facade holding a dataset; this module reads the session for it.
``build_workbook_from_facade`` is imported from here by metaseed-hub
(``tests/hub_contract.py``), so it stays importable at this path.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import TYPE_CHECKING

from metaseed.ui.helpers import to_dict
from metaseed.workbook.export import build_workbook_from_facade

if TYPE_CHECKING:
    from openpyxl import Workbook

    from metaseed.ui.state import AppState

__all__ = [
    "build_workbook",
    "build_workbook_from_facade",
    "export_to_bytes",
    "generate_filename",
]


def build_workbook(state: AppState) -> Workbook:
    """Build the workbook for the dataset in ``state``."""
    return build_workbook_from_facade(state.get_or_create_facade())


def export_to_bytes(state: AppState) -> BytesIO:
    """Export entity tree to Excel bytes.

    Args:
        state: The current AppState containing the entity tree.

    Returns:
        BytesIO containing the Excel file.
    """
    wb = build_workbook(state)
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def generate_filename(state: AppState) -> str:
    """Generate filename for the export.

    Args:
        state: The current AppState containing the entity tree.

    Returns:
        Filename string for the Excel export.
    """
    facade = state.get_or_create_facade()

    date_str = datetime.now(UTC).strftime("%y%m%d")
    version_str = facade.version.replace(".", "-")

    entity_id = "export"
    root_nodes = [n for n in state.nodes_by_id.values() if n.parent_id is None]
    if root_nodes:
        root_node = root_nodes[0]
        root_data = to_dict(root_node.instance) or {}
        if root_data.get("unique_id"):
            entity_id = (
                str(root_data["unique_id"]).replace("/", "-").replace(":", "-")[:30]
            )

    return f"{date_str}-{state.profile}-{version_str}-{entity_id}.xlsx"
