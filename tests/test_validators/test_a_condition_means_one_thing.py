"""A rule's ``condition`` means one thing whatever its ``type`` (#781).

Review finding 55: a ``type: conditional`` rule handed a comparison to the
presence-logic rule, which read ``>=`` as a field name and failed every record,
while the same condition without a type was checked as a range. The engine now
turns a condition into a rule in one place.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from metaseed.specs.schema import FieldType, ValidationRuleSpec
from metaseed.validators.engine import _create_rule_from_spec
from metaseed.validators.rules import DateRangeRule, NumericRangeRule

ENGINE = Path(__file__).resolve().parents[2] / "src/metaseed/validators/engine.py"

DATES = {"start_date": "2024-01-01", "end_date": "2024-02-01"}
REVERSED = {"start_date": "2024-02-01", "end_date": "2024-01-01"}


@pytest.mark.parametrize("rule_type", [None, "conditional"])
def test_a_comparison_is_a_date_range(rule_type: str | None) -> None:
    rule = _create_rule_from_spec(
        ValidationRuleSpec(
            name="study_dates", type=rule_type, condition="end_date >= start_date"
        )
    )

    assert isinstance(rule, DateRangeRule)
    assert rule.validate(DATES) == []
    assert rule.validate({}) == []
    assert rule.validate(REVERSED)


@pytest.mark.parametrize("rule_type", [None, "conditional"])
def test_a_comparison_of_numbers_is_a_numeric_range(rule_type: str | None) -> None:
    rule = _create_rule_from_spec(
        ValidationRuleSpec(name="depth", type=rule_type, condition="max_d >= min_d"),
        field_types={"max_d": FieldType.FLOAT, "min_d": FieldType.FLOAT},
    )

    assert isinstance(rule, NumericRangeRule)
    assert rule.validate({"max_d": 5.0, "min_d": 1.0}) == []
    assert rule.validate({"max_d": 1.0, "min_d": 5.0})


@pytest.mark.parametrize("rule_type", [None, "conditional"])
def test_a_range_from_a_condition_carries_the_rules_name(rule_type: str | None) -> None:
    rule = _create_rule_from_spec(
        ValidationRuleSpec(
            name="study_dates", type=rule_type, condition="end_date >= start_date"
        )
    )

    assert rule is not None
    assert rule.name == "study_dates"


def test_presence_logic_is_still_presence_logic() -> None:
    rule = _create_rule_from_spec(
        ValidationRuleSpec(name="id", type="conditional", condition="doi OR pubmed_id")
    )

    assert rule is not None
    assert rule.validate({"doi": "10.1000/x"}) == []
    assert rule.validate({})


def test_the_engine_turns_a_condition_into_a_rule_in_one_place() -> None:
    code = ENGINE.read_text()

    assert len(re.findall(r"\bConditionalRule\(", code)) == 1, (
        "build presence-logic rules only in the one condition helper (#781)"
    )
    assert len(re.findall(r"_range_rule\(\s*\*", code)) == 1, (
        "route a comparison condition to a range only in that helper (#781)"
    )
