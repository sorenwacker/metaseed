"""The stylesheet defines each selector once at the top level (#861).

Two rules for one selector both apply, merged by the cascade, so a property
only the earlier rule sets reaches what the later rule styles: a
``.notes-container`` rule from a removed notes page drew a card inside the
Spec Builder's Notes tab. Vulture cannot see CSS, so this is its vulture.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from metaseed.ui_assets import STATIC_DIR

STYLESHEETS = sorted((STATIC_DIR / "css").glob("*.css"))


def _top_level_selectors(css: str) -> Iterator[str]:
    """The selector of every rule outside an at-rule, comments removed."""
    text = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    depth = 0
    buffer = ""
    selector = ""
    for char in text:
        if char == "{":
            if depth == 0:
                selector = " ".join(buffer.split())
            depth += 1
            buffer = ""
        elif char == "}":
            depth -= 1
            if depth == 0 and not selector.startswith("@"):
                yield selector
            buffer = ""
        elif depth == 0:
            buffer += char


def test_the_parser_sees_a_selector_defined_twice() -> None:
    css = ".a { color: red; }\n@media (max-width: 1px) { .a { color: blue; } }\n.a { margin: 0; }"

    assert list(_top_level_selectors(css)) == [".a", ".a"]


def test_no_selector_is_defined_twice_at_the_top_level() -> None:
    assert STYLESHEETS
    for path in STYLESHEETS:
        seen: dict[str, int] = {}
        for selector in _top_level_selectors(path.read_text(encoding="utf-8")):
            seen[selector] = seen.get(selector, 0) + 1
        duplicated = sorted(selector for selector, count in seen.items() if count > 1)
        assert not duplicated, f"defined more than once in {path.name}: {duplicated}"
