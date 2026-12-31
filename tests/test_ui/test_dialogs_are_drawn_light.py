"""A dialog is drawn light, as the page is (docs/architecture/ui-helpers.md).

The Spec Builder's dialogs (``.modal-dialog``: **New Entity** and the rule
dialog) were dark green while every other dialog was white; in the rule
dialog **Save Rule**, dark on dark, and the close button barely showed.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import metaseed

_CSS = Path(metaseed.__file__).parent / "ui" / "static" / "css"

# Each dialog's surface: the element its content is drawn on.
_SURFACES = (".dialog", ".lookup-modal-content", ".modal-dialog")


def _declarations(selector: str) -> dict[str, str]:
    """The declarations of the rules for exactly ``selector``, in all stylesheets."""
    found: dict[str, str] = {}
    block = re.compile(
        rf"(?:^|[}}\s]){re.escape(selector)}\s*\{{([^}}]*)\}}", re.MULTILINE
    )
    for sheet in sorted(_CSS.glob("*.css")):
        for body in block.findall(sheet.read_text(encoding="utf-8")):
            for declaration in body.split(";"):
                name, _, value = declaration.partition(":")
                if value:
                    found[name.strip()] = value.strip()
    return found


@pytest.mark.parametrize("surface", _SURFACES)
def test_a_dialog_is_drawn_on_white(surface: str) -> None:
    assert _declarations(surface).get("background") == "white"


def test_the_builder_dialog_writes_in_the_page_s_ink() -> None:
    assert _declarations(".modal-body").get("color") == "var(--clr-ink)"
    assert _declarations(".modal-header h3").get("color") == "var(--clr-forest)"
