"""Presence-logic condition rules become native LinkML expressions with the same outcome.

Each rule is checked exhaustively: every combination of its fields being present
or absent, against metaseed's own rule and against the JSON Schema LinkML
generates from the native expression. See docs/architecture/linkml.md, *Mapping*.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from metaseed.specs.linkml import condition_fields, to_linkml
from metaseed.validators.rules import ConditionalRule
from tests.builtin_specs import builtin_only_loader
from tests.test_specs.test_linkml import SHIPPED


def _native_rules() -> list[tuple[str, str, str, str]]:
    """(profile, version, class, condition) for every rule written natively."""
    found = []
    for profile, version in SHIPPED:
        spec = builtin_only_loader(profile).load_profile(version, profile)
        for rule in spec.validation_rules:
            if not rule.condition or condition_fields(rule.condition) is None:
                continue
            fields = set(condition_fields(rule.condition) or [])
            targets = spec.entities if rule.applies_to == "all" else rule.applies_to
            for cls in targets:
                # A class without one of the rule's fields gets no native
                # expression, as the converter writes it.
                names = (
                    {f.name for f in spec.entities[cls].fields}
                    if cls in spec.entities
                    else set()
                )
                if fields <= names:
                    found.append((profile, version, cls, rule.condition))
    return found


NATIVE = sorted(set(_native_rules()))


def test_the_presence_rules_are_found() -> None:
    assert len({(p, c) for p, _v, _cls, c in NATIVE}) >= 14


def test_a_presence_rule_sits_on_its_class() -> None:
    spec = builtin_only_loader("isa").load_profile("1.0", "isa")

    publication = to_linkml(spec)["classes"]["Publication"]

    assert {
        "any_of": [
            {"slot_conditions": {"doi": {"required": True}}},
            {"slot_conditions": {"pubmed_id": {"required": True}}},
            {"slot_conditions": {"title": {"required": True}}},
        ]
    } in publication["all_of"]


def test_a_comparison_stays_metaseed_s_own() -> None:
    spec = builtin_only_loader("darwin-core").load_profile("1.0", "darwin-core")

    assert condition_fields("maximumDepthInMeters >= minimumDepthInMeters") is None
    assert "all_of" not in to_linkml(spec)["classes"]["Location"]


def _expression(profile: str, version: str, cls: str, condition: str) -> dict[str, Any]:
    spec = builtin_only_loader(profile).load_profile(version, profile)
    expressions = to_linkml(spec)["classes"][cls]["all_of"]
    rules = [r for r in spec.validation_rules if r.condition]
    # Expressions are written in rule order, one per native rule of the class.
    native = [
        r.condition
        for r in rules
        if condition_fields(r.condition) is not None
        and (r.applies_to == "all" or cls in r.applies_to)
        and set(condition_fields(r.condition))
        <= {f.name for f in spec.entities[cls].fields}
    ]
    return expressions[native.index(condition)]


@pytest.mark.parametrize(("profile", "version", "cls", "condition"), NATIVE)
def test_linkml_and_metaseed_agree_on_every_case(
    profile: str, version: str, cls: str, condition: str, tmp_path: Path
) -> None:
    import jsonschema
    from linkml.generators.jsonschemagen import JsonSchemaGenerator

    fields = condition_fields(condition)
    assert fields is not None
    schema = {
        "id": "urn:test:rule",
        "name": "rule",
        "prefixes": {"linkml": "https://w3id.org/linkml/"},
        "imports": ["linkml:types"],
        "default_range": "string",
        "classes": {
            "Record": {
                "tree_root": True,
                "attributes": {name: {} for name in fields},
                "all_of": [_expression(profile, version, cls, condition)],
            }
        },
    }
    path = tmp_path / "rule.yaml"
    path.write_text(yaml.safe_dump(schema))
    generated = json.loads(
        JsonSchemaGenerator(str(path), top_class="Record").serialize()
    )
    validator = jsonschema.Draft202012Validator(generated)
    rule = ConditionalRule(condition)

    for present in itertools.product([True, False], repeat=len(fields)):
        record = {name: "x" for name, here in zip(fields, present, strict=True) if here}
        assert validator.is_valid(record) == (rule.validate(record) == []), (
            condition,
            record,
        )
