"""The stylesheet: one entry point importing hashed parts (#632), each
selector defined once at the top level (#861).

Two rules for one selector both apply, merged by the cascade, so a property
only the earlier rule sets reaches what the later rule styles: a
``.notes-container`` rule from a removed notes page drew a card inside the
Spec Builder's Notes tab. Vulture cannot see CSS, so this is its vulture.

``style.css`` only imports the parts, each by its content hash: a part a
browser cached is fetched again once it changes, though only ``style.css``
carries the release version (docs/architecture/ui-helpers.md).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator

from metaseed.ui_assets import STATIC_DIR, stylesheet_text

CSS_DIR = STATIC_DIR / "css"
IMPORT = re.compile(r'@import url\("(?P<part>[^"?]+)\?h=(?P<hash>[0-9a-f]+)"\);')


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
    """Across the parts: a rule moved to another part still counts."""
    seen: dict[str, int] = {}
    for selector in _top_level_selectors(stylesheet_text()):
        seen[selector] = seen.get(selector, 0) + 1
    duplicated = sorted(selector for selector, count in seen.items() if count > 1)
    assert seen and not duplicated, f"defined more than once: {duplicated}"


def _imports() -> list[re.Match[str]]:
    return list(IMPORT.finditer((CSS_DIR / "style.css").read_text(encoding="utf-8")))


def test_style_css_holds_only_the_imports_of_its_parts() -> None:
    entry = (CSS_DIR / "style.css").read_text(encoding="utf-8")
    rest = IMPORT.sub("", re.sub(r"/\*.*?\*/", "", entry, flags=re.DOTALL))

    assert _imports(), "style.css imports no part"
    assert not rest.strip(), f"style.css holds more than imports: {rest.strip()[:80]!r}"


def test_every_part_is_imported_once() -> None:
    imported = [match["part"] for match in _imports()]
    parts = sorted(path.name for path in CSS_DIR.glob("style-*.css"))

    assert sorted(imported) == parts, "a part is not imported, or imported twice"


def test_each_import_names_its_part_s_current_hash() -> None:
    """Run ``make stylesheet`` when this fails."""
    stale = [
        match["part"]
        for match in _imports()
        if match["hash"]
        != hashlib.sha256((CSS_DIR / match["part"]).read_bytes()).hexdigest()[:12]
    ]

    assert not stale, f"stale hash in style.css, run make stylesheet: {stale}"


def test_the_text_is_the_parts_in_import_order() -> None:
    parts = [
        (CSS_DIR / match["part"]).read_text(encoding="utf-8") for match in _imports()
    ]

    assert stylesheet_text() == "".join(parts)


def test_a_host_s_split_stylesheet_is_read_and_stamped(tmp_path) -> None:
    """A host passes its own entry stylesheet (metaseed-hub splits hub.css)."""
    from metaseed.ui_assets import stamp_stylesheet

    (tmp_path / "host-b.css").write_text(".b { color: red; }\n")
    (tmp_path / "host-a.css").write_text(".a { color: blue; }\n")
    entry = tmp_path / "host.css"
    entry.write_text('@import url("host-b.css?h=");\n@import url("host-a.css?h=");\n')

    assert stamp_stylesheet(entry) is True
    assert stamp_stylesheet(entry) is False, "a second run has nothing to change"
    digest = hashlib.sha256(b".b { color: red; }\n").hexdigest()[:12]
    assert f'host-b.css?h={digest}"' in entry.read_text()
    assert stylesheet_text(entry) == ".b { color: red; }\n.a { color: blue; }\n"
