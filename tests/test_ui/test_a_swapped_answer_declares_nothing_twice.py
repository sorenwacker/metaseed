"""A script in an htmx answer runs again on every swap of that answer.

A top-level ``const``, ``let`` or ``class`` in such a script is declared in the
page's one global scope, so the second swap throws on the redeclaration and
the rest of the script never runs. The record form's validation result
declared ``const errorFields``: the second **Validate** threw, and the form
kept marking the field of the first one (the date rule's result listed the end
date while the form marked the start date). A swapped template's script
declares functions, which may be declared again, or works inside a function;
shared behaviour belongs in a static script.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import metaseed

_TEMPLATES = Path(metaseed.__file__).parent / "ui" / "templates"
_PLUGIN_TEMPLATES = sorted(
    (Path(__file__).parents[2] / "packages").glob("*/src/metaseed/*/ui/templates")
)

# Rendered once per page load, never swapped: their scripts run once.
_PAGE_FRAMES = {
    "spec_builder/frame.html": "its editor_scripts macro is called once, at the "
    "end of a page's body",
}

# Any case, and an end tag with attributes, as a browser reads them.
_INLINE_SCRIPT = re.compile(
    r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script[^>]*>", re.DOTALL | re.IGNORECASE
)
_JINJA = re.compile(r"\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}", re.DOTALL)
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
_STRING = re.compile(
    r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`", re.DOTALL
)
_DECLARATION = re.compile(r"(?<![\w$.])(const|let|class)\s+([A-Za-z_$][\w$]*)")


def _is_page(template: Path, root: Path) -> bool:
    source = template.read_text(encoding="utf-8")
    name = template.relative_to(root).as_posix()
    return "<html" in source or "{% extends" in source or name in _PAGE_FRAMES


def _top_level_declarations(script: str) -> list[str]:
    """The names a script declares with const, let or class outside any block."""
    code = _STRING.sub('""', _COMMENT.sub("", _JINJA.sub("0", script)))
    names = []
    depth = 0
    for index, char in enumerate(code):
        if char in "{([":
            depth += 1
        elif char in "})]":
            depth -= 1
        elif depth == 0:
            match = _DECLARATION.match(code, index)
            if match:
                names.append(f"{match.group(1)} {match.group(2)}")
    return names


def _swapped_templates() -> list[tuple[Path, Path]]:
    return [
        (root, template)
        for root in (_TEMPLATES, *_PLUGIN_TEMPLATES)
        for template in sorted(root.rglob("*.html"))
        if not _is_page(template, root)
    ]


def test_the_scan_sees_the_answers_and_the_declarations() -> None:
    """Guards the scan itself: it reaches the answers, and it finds a top-level
    declaration while passing one inside a function or a block."""
    names = {t.relative_to(r).as_posix() for r, t in _swapped_templates()}
    assert {"components/validation_result.html", "seek/_sync_result.html"} <= names
    assert _top_level_declarations(
        "const a = 1; function f() { const b = 2; } { let c = 3; } class D {}"
    ) == ["const a", "class D"]


@pytest.mark.parametrize(
    ("root", "template"),
    _swapped_templates(),
    ids=lambda value: value.name if isinstance(value, Path) else str(value),
)
def test_a_swapped_template_declares_nothing_at_the_top_level(
    root: Path, template: Path
) -> None:
    source = template.read_text(encoding="utf-8")
    declared = [
        name
        for script in _INLINE_SCRIPT.findall(source)
        for name in _top_level_declarations(script)
    ]
    assert declared == [], (
        f"{template.relative_to(root)} declares {declared} at the top level of a "
        "script a second swap runs again"
    )
