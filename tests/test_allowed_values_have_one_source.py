"""A field's allowed values are read from ``FieldSpec.allowed_values`` only (#535).

Each reader that resolved them itself chose its own order or read only one
spelling: the hub's form read only the enum, the local form neither, so one
field was a dropdown in one form and a text box in another. The allowed values
are ``constraints.enum``; ``options`` are suggestions, never enforced (#776).
They were once "two spellings of one setting", and forms, the workbook and the
LinkML export offered suggestions as the allowed values while validation never
checked them. Code that reads ``options`` presents them as suggestions, in the
modules listed here.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_FALLBACK = re.compile(
    r"options\b[^\n]*(\n[^\n]*){0,2}constraints\.enum"
    r"|options\b[^\n]*\bor\b[^\n]*\benum\b|\benum\b[^\n]*\bor\b[^\n]*\boptions\b"
)

#: The modules that read a field's ``options``, each as suggestions: the field
#: description, the form and table data, the heading note, the workbook's
#: suggestion lists, the Spec Builder's form and agent tool, and the
#: comparison, which counts them as metadata.
_READS_SUGGESTIONS = {
    "src/metaseed/specs/schema.py",
    "src/metaseed/forms/__init__.py",
    "src/metaseed/ui/helpers/table_helpers.py",
    "src/metaseed/specs/heading_note.py",
    "src/metaseed/workbook/controlled_terms.py",
    "src/metaseed/specs/field_form.py",
    "src/metaseed/agent/mcp/tools/spec_builder.py",
    "src/metaseed/specs/compare.py",
}
_READS_OPTIONS = re.compile(r"""(?<!\bcli)\.options\b(?![(.])|["']options["']""")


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
        f"read field.allowed_values, filled from FieldSpec.allowed_values(): {offenders}"
    )


def test_the_gate_sees_a_resolving_reader() -> None:
    planted = "values = field.options or (field.constraints.enum if field.constraints else None)"
    planted_note = 'allowed = getattr(field, "options", None) or declared("enum")'

    assert _FALLBACK.search(planted)
    assert _FALLBACK.search(planted_note)


def test_only_the_listed_modules_read_options() -> None:
    offenders = [
        str(p.relative_to(ROOT))
        for p in [*_python_sources(), ROOT / "src/metaseed/specs/schema.py"]
        if str(p.relative_to(ROOT)) not in _READS_SUGGESTIONS
        and _READS_OPTIONS.search(_code(p))
    ]

    assert not offenders, (
        f"options are suggestions (#776); list the module only if it presents "
        f"them as such: {offenders}"
    )


def test_the_options_gate_sees_a_reader() -> None:
    assert _READS_OPTIONS.search("values = field.options")
    assert _READS_OPTIONS.search('values = info["options"]')
    assert not _READS_OPTIONS.search("query.options(selectinload(x))")
    assert not _READS_OPTIONS.search("from metaseed.cli.options import ProfileOption")
