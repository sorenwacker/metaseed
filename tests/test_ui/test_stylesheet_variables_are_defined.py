"""Every CSS variable the stylesheet uses without a fallback is defined (261229).

A declaration naming an undefined custom property is dropped by the browser
without a word. Twelve such names had crept in: the dataset's validation panel
used ``var(--clr-bg)``, had no background, and the page showed through it.
See docs/architecture/ui-helpers.md, *stylesheet*.
"""

from __future__ import annotations

import re

from metaseed.ui_assets import stylesheet_text

_DEFINED = re.compile(r"(--[\w-]+)\s*:")
_USED_BARE = re.compile(r"var\(\s*(--[\w-]+)\s*\)")


def test_the_pattern_tells_a_bare_use_from_one_with_a_fallback() -> None:
    text = "a { color: var(--x); border: var(--y, red); }"

    assert _USED_BARE.findall(text) == ["--x"]


def test_every_bare_variable_is_defined() -> None:
    text = stylesheet_text()
    defined = set(_DEFINED.findall(text))

    assert sorted(set(_USED_BARE.findall(text)) - defined) == []
