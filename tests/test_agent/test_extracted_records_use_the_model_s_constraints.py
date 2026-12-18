"""An extracted record is checked by the same constraints as any record (#712).

``ExtractionContext.validate_instance`` checked field constraints with a copy
of its own. It read a list field's enum against the whole list, so a list
value was never one of the allowed values and every row was reported, though
the model factory -- which every other path checks through -- accepts it.
"""

from __future__ import annotations

import time

import pytest

from metaseed.extraction.core import ExtractionContext
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import Constraints, FieldSpec, FieldType


def _context_with(field: FieldSpec) -> ExtractionContext:
    """MIAPPE 1.2 with ``field`` added to the Investigation."""
    profile = SpecLoader().load_profile("1.2", "miappe")
    investigation = profile.entities["Investigation"]
    entities = dict(profile.entities)
    entities["Investigation"] = investigation.model_copy(
        update={"fields": [*investigation.fields, field]}
    )
    return ExtractionContext(profile.model_copy(update={"entities": entities}))


def _issues(field: FieldSpec, value: object) -> list[str]:
    record = {"unique_id": "INV-1", "title": "T", field.name: value}
    return [
        issue.message
        for issue in _context_with(field).validate_instance(record, "Investigation")
        if issue.field == field.name
    ]


TAGS = FieldSpec(
    name="tags",
    type=FieldType.LIST,
    items="string",
    constraints=Constraints(enum=["a", "b"]),
)


def test_a_list_of_allowed_values_passes() -> None:
    assert _issues(TAGS, ["a", "b"]) == []


def test_a_list_holding_another_value_is_reported() -> None:
    assert _issues(TAGS, ["a", "z"])


@pytest.mark.parametrize(
    ("constraints", "good", "bad"),
    [
        (Constraints(pattern=r"^PXD[0-9]+$"), "PXD000001", "BAD"),
        (Constraints(max_length=0), "", "x"),
        (Constraints(min_length=2), "ab", "a"),
    ],
    ids=["pattern", "max-length-zero", "min-length"],
)
def test_a_string_constraint_still_holds(constraints, good, bad) -> None:
    field = FieldSpec(name="code", type=FieldType.STRING, constraints=constraints)

    assert _issues(field, good) == []
    assert _issues(field, bad)


def test_list_cardinality_still_holds() -> None:
    field = FieldSpec(
        name="codes",
        type=FieldType.LIST,
        items="string",
        constraints=Constraints(min_items=2, max_items=3),
    )

    assert _issues(field, ["a", "b"]) == []
    assert _issues(field, ["a"])
    assert _issues(field, ["a", "b", "c", "d"])


def test_a_catastrophic_pattern_is_answered_fast() -> None:
    """``^(a+)+$`` stalls a backtracking matcher for tens of seconds on this."""
    field = FieldSpec(
        name="code", type=FieldType.STRING, constraints=Constraints(pattern=r"^(a+)+$")
    )

    start = time.monotonic()
    found = _issues(field, "a" * 40 + "!")

    assert time.monotonic() - start < 2.0
    assert found


def test_the_agent_does_not_check_constraints_itself() -> None:
    """A second constraint check is how the two came to disagree."""
    from pathlib import Path

    from metaseed.extraction import core

    source = Path(core.__file__).read_text(encoding="utf-8")
    assert "constraints.enum" not in source
    assert "constraints.pattern" not in source


def test_too_few_entries_in_a_plain_list_is_unfinished_not_wrong() -> None:
    """As the engine says of a list of records: it does not block a draft (#246)."""
    from metaseed.validators import validate_entity

    keywords = [
        (e.rule, e.kind.value)
        for e in validate_entity(
            {"keywords": []}, entity_type="Study", profile="rembi", version="1.5"
        )
        if e.field == "keywords"
    ]
    # Once, by the required-field rule: an empty list is a field not filled in.
    assert keywords == [("required_fields", "completeness")], keywords


def test_a_plain_list_is_checked_by_the_one_validator() -> None:
    from metaseed import MetaseedClient

    client = MetaseedClient.from_spec(_context_with(TAGS).profile)
    client.create_entity(
        "Investigation",
        {"unique_id": "INV-1", "title": "T", "tags": ["a", "z"]},
        skip_validation=True,
    )

    found = [i.kind for i in client.validate().issues if i.field.startswith("tags")]
    assert found == ["value"], client.validate().issues
