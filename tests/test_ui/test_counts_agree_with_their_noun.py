"""A count is written with its noun in the number it needs (261229).

The pages wrote "1 items" and "1 root entities", and Import "Imported 1
entities": each count was followed by a fixed plural. Templates use the
``count`` macro, scripts ``countOf``, Python messages ``count_of``.
See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re

from jinja2 import Environment, FileSystemLoader

from metaseed.ui_assets import STATIC_DIR, TEMPLATES_DIR
from metaseed.wording import count_of

_CORE = TEMPLATES_DIR.parents[1]

_NOUNS = r"(?:root )?(?:entities|items|records|errors|fields|datasets|rows|versions)\b"
_FIXED_PLURAL = re.compile(rf"(?:\}}\}}|\)\s*\+\s*')\s*{_NOUNS}")


def test_the_macro_writes_one_and_many() -> None:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    macro = env.get_template("components/count.html").module.count

    assert [str(macro(n, "entity", "entities")) for n in (0, 1, 2)] == [
        "0 entities",
        "1 entity",
        "2 entities",
    ]
    assert str(macro(1, "item")) == "1 item"


def test_the_pattern_sees_a_fixed_plural() -> None:
    assert _FIXED_PLURAL.search("{{ rows|length }} items")
    assert _FIXED_PLURAL.search("escapeHtml(ds.entity_count) + ' entities")


def test_no_count_is_followed_by_a_fixed_plural() -> None:
    sources = [*TEMPLATES_DIR.rglob("*.html"), *(STATIC_DIR / "js").glob("*.js")]
    fixed = [
        f"{source.name}: {match[0]}"
        for source in sources
        for match in _FIXED_PLURAL.finditer(source.read_text(encoding="utf-8"))
    ]
    assert fixed == []


# An f-string placeholder that holds a count (a len(), a *count or a total),
# then a plural noun.
_PYTHON_FIXED_PLURAL = re.compile(
    rf"\{{[^{{}}]*(?:len\(|count|total)[^{{}}]*\}} {_NOUNS}"
)


def test_count_of_writes_one_and_many() -> None:
    assert [count_of(n, "entity", "entities") for n in (0, 1, 2)] == [
        "0 entities",
        "1 entity",
        "2 entities",
    ]
    assert count_of(1, "row") == "1 row"


def test_the_python_pattern_sees_a_counted_plural_only() -> None:
    assert _PYTHON_FIXED_PLURAL.search("f\"Imported {info['entity_count']} entities\"")
    assert not _PYTHON_FIXED_PLURAL.search('f"{entity} fields were reordered"')


def test_no_python_message_follows_a_count_with_a_fixed_plural() -> None:
    fixed = [
        f"{source.relative_to(_CORE)}: {match[0]}"
        for source in _CORE.rglob("*.py")
        for match in _PYTHON_FIXED_PLURAL.finditer(source.read_text(encoding="utf-8"))
    ]
    assert fixed == []
