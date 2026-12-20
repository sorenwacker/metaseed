"""Every reader asks ``applies_to_entity`` which entities a rule covers.

Review finding 35: the LinkML export iterated ``applies_to`` itself, so a
single name (``applies_to: Study``) was read letter by letter and a list
matched exact-case: no class expression was written for either. The uniqueness
check, the web interface's rule list, the merge view and the spec builder's
rename and delete each compared names their own way too.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.linkml import to_linkml
from metaseed.specs.schema import ProfileSpec


def _spec(applies_to: object, rule: dict[str, object]) -> ProfileSpec:
    return ProfileSpec.model_validate(
        {
            "name": "test-applies-to",
            "version": "1.0",
            "root_entity": "Study",
            "entities": {
                "Study": {
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True},
                        {"name": "a", "type": "string"},
                        {"name": "b", "type": "string"},
                    ]
                }
            },
            "validation_rules": [{"name": "r", "applies_to": applies_to, **rule}],
        }
    )


@pytest.mark.parametrize("applies_to", ["Study", ["study"], ["Study"]])
def test_the_linkml_export_writes_the_rule_on_the_class(applies_to: object) -> None:
    schema = to_linkml(_spec(applies_to, {"condition": "a OR b"}))

    assert schema["classes"]["Study"].get("all_of"), applies_to


def test_a_uniqueness_rule_naming_the_entity_another_way_is_checked() -> None:
    from metaseed import MetaseedClient

    client = MetaseedClient.from_spec(
        _spec(
            ["stu-dy"],
            {"type": "uniqueness", "field": "a", "unique_within": "global"},
        )
    )
    for code in ("S1", "S2"):
        client.create_entity("Study", {"code": code, "a": "same"}, skip_validation=True)

    assert any(i.field == "a" for i in client.validate().issues)


def test_deleting_an_entity_drops_it_from_a_rule_naming_it_another_way() -> None:
    builder = SpecBuilder.from_spec(_spec(["study"], {"condition": "a OR b"}))
    builder.add_entity("Other")
    builder.set_root_entity("Other")

    builder.delete_entity("Study")

    assert builder.spec.validation_rules == []


def test_renaming_an_entity_renames_a_rule_naming_it_another_way() -> None:
    builder = SpecBuilder.from_spec(_spec("study", {"condition": "a OR b"}))

    builder.rename_entity("Study", "Trial")

    assert builder.spec.validation_rules[0].applies_to in ("Trial", ["Trial"])


def test_no_reader_decides_coverage_itself() -> None:
    """A line reading ``.applies_to`` passes it to schema.py's helpers.

    ``applies_to_entity`` answers whether a rule covers an entity;
    ``rename_in_applies_to`` follows a rename or delete. Allowed besides: the
    ``"all"`` test, an assignment or a copy into a keyword argument, ``adapters.py`` (an action's own method of
    that name), the spec builder's form (it parses the field) and
    ``documentation.py`` (it prints the names).
    """
    src = Path(__file__).resolve().parents[2] / "src" / "metaseed"
    allowed_files = {
        "adapters.py",
        "web/spec_editor/routes_rules.py",
        "specs/documentation.py",
    }
    helper = re.compile(r"(?<!\w)(applies_to_entity|rename_in_applies_to)\(")
    offenders = [
        f"{path.relative_to(src)}:{number}"
        for path in sorted(src.rglob("*.py"))
        if str(path.relative_to(src)) not in allowed_files
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if re.search(r"\.applies_to\b", line)
        and not helper.search(line)
        and not re.search(
            r'\.applies_to == "all"|\.applies_to = |applies_to=\w+\.applies_to,', line
        )
    ]

    assert offenders == []
