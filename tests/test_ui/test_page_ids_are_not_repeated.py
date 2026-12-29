"""A partial does not reuse an id of the page it is rendered into (261229).

The record form's validation result had the id of the dataset's validation
panel, ``validation-results``: on a record form, **Validate** in the dataset bar
wrote into the form's copy, below its buttons, and the panel stayed empty.
An element that replaces the page's on purpose (``hx-swap-oob``) is the one
allowed repeat. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re

from metaseed.ui_assets import TEMPLATES_DIR

_ID = re.compile(
    r'<[a-z]+\b(?P<attrs>[^>]*)\bid="(?P<id>[A-Za-z][\w-]*)"(?P<rest>[^>]*)>'
)


def _ids(text: str, *, replacing_allowed: bool) -> set[str]:
    return {
        m["id"]
        for m in _ID.finditer(text)
        if not (replacing_allowed and "hx-swap-oob" in m["attrs"] + m["rest"])
    }


def test_the_pattern_allows_an_out_of_band_replacement_only() -> None:
    text = '<div id="a" hx-swap-oob="true"></div><div id="b"></div>'

    assert _ids(text, replacing_allowed=True) == {"b"}


def test_no_partial_reuses_an_id_of_the_page() -> None:
    page = _ids((TEMPLATES_DIR / "base.html").read_text(), replacing_allowed=False)
    page |= _ids(
        (TEMPLATES_DIR / "partials" / "header.html").read_text(),
        replacing_allowed=False,
    )
    reused = {
        str(partial.relative_to(TEMPLATES_DIR)): sorted(both)
        for folder in ("partials", "components")
        for partial in (TEMPLATES_DIR / folder).rglob("*.html")
        if partial.name != "header.html"
        if (both := page & _ids(partial.read_text(), replacing_allowed=True))
    }
    assert reused == {}
