"""No control is shown only while the mouse rests over something.

A keyboard or a touch screen cannot hover. The dataset card's **Push to hub**
and **Delete** were transparent until the pointer moved over the card, so they
could not be found without a mouse. See the rule in
docs/specification/system-specification.md, *Pages in the web interface*.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STYLE_SHEETS = sorted(
    [
        *ROOT.glob("src/metaseed/ui/static/css/*.css"),
        *ROOT.glob("packages/*/src/**/*.css"),
    ]
)

_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_REVEALS = re.compile(
    r"opacity\s*:\s*1\b|visibility\s*:\s*visible|display\s*:\s*(?!none\b)[a-z-]+"
)
#: ``:hover`` on one element followed by a combinator: it styles another one.
_HOVER_ON_ANOTHER = re.compile(r":hover\b[^,]*?(\s+|\s*[>+~]\s*)[.#\[a-zA-Z*]")


def _hover_only_reveals(css: str) -> list[str]:
    """Rules that reveal an element when another is hovered, with no other way in.

    A rule whose selector list also reveals the element without hovering (an
    editing state, ``:focus-within``) is not one: the keyboard reaches it.
    """
    found = []
    for selectors, body in _RULE.findall(
        re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    ):
        listed = [" ".join(s.split()) for s in selectors.split(",") if s.strip()]
        if not _REVEALS.search(body) or not listed:
            continue
        if all(":hover" in s for s in listed) and any(
            _HOVER_ON_ANOTHER.search(s) for s in listed
        ):
            found.append(", ".join(listed))
    return found


def test_the_check_finds_a_control_revealed_by_hover_alone() -> None:
    assert _hover_only_reveals(
        ".card { opacity: 0 } .card:hover .actions { opacity: 1 }"
    ) == [".card:hover .actions"]
    assert (
        _hover_only_reveals(
            ".cell:hover .lookup, .cell.editing .lookup { display: block }"
        )
        == []
    )


def test_no_style_sheet_reveals_a_control_on_hover_alone() -> None:
    assert STYLE_SHEETS, "no style sheets found"
    offenders = [
        f"{path.relative_to(ROOT)}: {rule}"
        for path in STYLE_SHEETS
        for rule in _hover_only_reveals(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []
