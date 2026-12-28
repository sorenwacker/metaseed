"""A profile passed in memory enforces a rule's enum, pattern and range (#876).

The engine leaves those four constraints to the field's model, and the loader
copies a rule's onto the field it names. ``MetaseedClient.from_spec`` and
``ProfileFacade(name, spec=...)`` built the graph from the profile as given, so
on metaseed-hub, which builds every dataset on a stored profile this way, such a
rule was enforced nowhere: a value outside the rule's enum validated clean.
"""

from __future__ import annotations

from typing import Any

import pytest

from metaseed.api.client import MetaseedClient
from metaseed.api.errors import ValidationError
from metaseed.facade import ProfileFacade
from metaseed.specs.schema import ProfileSpec
from tests.engine_of import engine_of


def _profile() -> dict[str, Any]:
    return {
        "version": "1.0",
        "name": "test-rule-constraints",
        "root_entity": "Sample",
        "entities": {
            "Sample": {
                "fields": [
                    {
                        "name": "unique_id",
                        "type": "string",
                        "required": True,
                        "example": "S1",
                    },
                    {"name": "kind", "type": "string", "example": "a"},
                    {"name": "code", "type": "string", "example": "AB"},
                    {"name": "depth", "type": "float", "example": 1.0},
                ]
            }
        },
        "validation_rules": [
            {
                "name": "kind_values",
                "field": "kind",
                "applies_to": ["Sample"],
                "enum": ["a", "b"],
            },
            {
                "name": "code_shape",
                "field": "code",
                "applies_to": ["Sample"],
                "pattern": "^[A-Z]{2}$",
            },
            {
                "name": "depth_range",
                "field": "depth",
                "applies_to": ["Sample"],
                "maximum": 10,
            },
        ],
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [("kind", "zzz"), ("code", "abc"), ("depth", 99.0)],
)
def test_a_value_breaking_a_rule_is_reported(field: str, value: object) -> None:
    client = MetaseedClient.from_spec(_profile())
    engine_of(client).load_from_dict(
        [{"_type": "Sample", "_id": "s1", "unique_id": "S1", field: value}]
    )

    issues = client.validate().issues

    assert [issue.field for issue in issues] == [field]


def test_a_new_record_breaking_a_rule_is_refused() -> None:
    client = MetaseedClient.from_spec(_profile())

    with pytest.raises(ValidationError, match="'a' or 'b'"):
        client.create_entity("Sample", {"unique_id": "S1", "kind": "zzz"})


def test_the_editor_offers_the_rules_values() -> None:
    facade = ProfileFacade("test-rule-constraints", spec=ProfileSpec(**_profile()))

    assert facade.Sample.field_info("kind")["allowed_values"] == [
        "a",
        "b",
    ]


def test_the_callers_profile_is_left_as_it_was() -> None:
    """A Spec Builder draft must not gain constraints its author did not declare."""
    spec = ProfileSpec(**_profile())

    ProfileFacade("test-rule-constraints", spec=spec)

    assert all(field.constraints is None for field in spec.entities["Sample"].fields)
