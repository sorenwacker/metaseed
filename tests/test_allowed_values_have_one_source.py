"""A field's allowed values are read from ``FieldSpec.allowed_values`` only (#535).

``options`` and ``constraints.enum`` are two spellings of one setting. Each
reader that resolved them itself chose its own order or read one of the two:
the hub's form read only the enum, the local form neither, so one field was a
dropdown in one form and a text box in another.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_FALLBACK = re.compile(r"options\b[^\n]*(\n[^\n]*){0,2}constraints\.enum")


def _python_sources() -> list[Path]:
    return [
        p
        for base in (ROOT / "src", *sorted((ROOT / "packages").glob("*/src")))
        for p in base.rglob("*.py")
        if p != ROOT / "src/metaseed/specs/schema.py"
    ]


def _dataset_templates() -> list[Path]:
    templates = ROOT / "src/metaseed/ui/templates"
    return [p for p in templates.rglob("*.html") if "spec_builder" not in p.parts]


def _code(path: Path) -> str:
    # Docstrings and comments may name the rule; only code must not repeat it.
    return re.sub(r'""".*?"""|#[^\n]*', "", path.read_text(), flags=re.DOTALL)


def test_no_code_resolves_options_and_the_enum_itself() -> None:
    offenders = [
        str(p.relative_to(ROOT))
        for p in _python_sources()
        if _FALLBACK.search(_code(p))
    ]

    assert not offenders, f"use FieldSpec.allowed_values(): {offenders}"


def test_no_dataset_template_reads_the_enum() -> None:
    offenders = [
        str(p.relative_to(ROOT))
        for p in _dataset_templates()
        if re.search(
            r"\.enum\b", re.sub(r"\{#.*?#\}", "", p.read_text(), flags=re.DOTALL)
        )
    ]

    assert not offenders, (
        f"read field.options, filled from FieldSpec.allowed_values(): {offenders}"
    )


def test_the_gate_sees_a_resolving_reader() -> None:
    planted = "values = field.options or (field.constraints.enum if field.constraints else None)"

    assert _FALLBACK.search(planted)
