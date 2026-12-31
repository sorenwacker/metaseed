"""Browser tests type over a table cell's text instead of clearing it (261231).

Clicking a cell opens its editor with the text selected, and the page closes
the editor 100 ms after its input loses the focus. WebDriver's ``clear()``
blurs the input once it is empty, so a keystroke sent after it found the cell
closed whenever the machine was busy: the suggestions walk failed under ``-n 4``
with "element not interactable" and passed alone. A function that works on a
table cell therefore types over the selected text; see
docs/development/testing.md, *Waiting for elements*.
"""

from __future__ import annotations

import ast
import re

from tests.test_ui.test_browser_tests_wait_for_what_they_touch import (
    _ROOT,
    _browser_test_files,
)


def _functions_clearing_a_cell() -> list[str]:
    found = []
    for path in _browser_test_files():
        text = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                body = ast.get_source_segment(text, node) or ""
                if ".clear()" in body and re.search("cell", body, re.IGNORECASE):
                    found.append(f"{path.relative_to(_ROOT)}::{node.name}")
    return found


def test_no_browser_test_clears_a_table_cell() -> None:
    assert _functions_clearing_a_cell() == []
