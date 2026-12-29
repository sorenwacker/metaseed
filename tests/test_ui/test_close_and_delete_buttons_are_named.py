"""A button that shows only the multiplication sign says what it does (261229).

Found walking through a dataset: the sign beside a record in the list deletes
it, and nothing on the button said so to a screen reader or on hover. A glyph
is no name; each such button carries an ``aria-label``.
See docs/getting-started/quickstart.md, *Web UI*.
"""

from __future__ import annotations

import re
from pathlib import Path

from metaseed.ui_assets import STATIC_DIR, TEMPLATES_DIR

_PACKAGES = Path(__file__).resolve().parents[2] / "packages"

# A button whose whole content is the multiplication sign, in a template or in
# the markup a script writes.
_GLYPH_BUTTON = re.compile(
    r"<button(?P<attrs>[^>]*)>\s*(?:&times;|\u00d7|\\u00d7)\s*</button>"
)


def _sources() -> list[Path]:
    return [
        *TEMPLATES_DIR.rglob("*.html"),
        *(STATIC_DIR / "js").glob("*.js"),
        *_PACKAGES.glob("*/src/**/templates/**/*.html"),
    ]


def test_the_pattern_sees_an_unnamed_and_a_named_glyph_button() -> None:
    unnamed = '<button class="x" onclick="close()">&times;</button>'
    named = '<button aria-label="Close" onclick="close()">&times;</button>'

    assert [
        "aria-label=" in m["attrs"] for m in _GLYPH_BUTTON.finditer(unnamed + named)
    ] == [
        False,
        True,
    ]


def test_every_glyph_button_has_an_aria_label() -> None:
    unnamed = [
        f"{source.name}: {match[0].split('>')[0]}>"
        for source in _sources()
        for match in _GLYPH_BUTTON.finditer(source.read_text(encoding="utf-8"))
        if "aria-label=" not in match["attrs"]
    ]
    assert unnamed == []
