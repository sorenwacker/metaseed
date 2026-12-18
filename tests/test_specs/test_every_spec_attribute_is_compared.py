"""No profile or entity attribute changes unseen (#836, review R094).

The profile attributes the comparison read were a hand-kept list without
``seek``: two profiles differing in their SEEK template group compared as
identical, with bump ``none``.
"""

from __future__ import annotations

from metaseed.specs.compare import compare_specs
from metaseed.specs.schema import EntityDefSpec, ProfileSpec

_PROFILE = {
    "name": "test-compare",
    "version": "1.0",
    "root_entity": "Study",
    "entities": {
        "Study": {"fields": [{"name": "unique_id", "type": "string", "example": "S"}]}
    },
}


def test_a_changed_seek_template_group_is_a_change() -> None:
    old = ProfileSpec.model_validate({**_PROFILE, "seek": {"template_group": "a"}})
    new = ProfileSpec.model_validate({**_PROFILE, "seek": {"template_group": "b"}})

    comparison = compare_specs(old, new)

    assert [c.attribute for c in comparison.changes] == ["seek"]
    assert comparison.required_bump == "minor"


def test_every_profile_and_entity_attribute_is_compared() -> None:
    from metaseed.specs import compare

    profile_rules = {"entities", "validation_rules", "root_entity"}
    not_content = {"name", "version", "spec_version"}
    assert set(compare.PROFILE_METADATA_ATTRIBUTES) == (
        set(ProfileSpec.model_fields) - profile_rules - not_content
    )
    assert set(compare.ENTITY_METADATA_ATTRIBUTES) == (
        set(EntityDefSpec.model_fields) - {"fields"}
    )
