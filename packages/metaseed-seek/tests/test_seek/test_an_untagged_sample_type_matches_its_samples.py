"""An untagged Sample Type plans the columns its Samples are posted with (#686).

The sync posts a Sample of an untagged entity with its core fields (`name`,
`identifier`, `unique_id`, `title`, `description`) moved onto SEEK's `Title` and
`Description`. The Sample Type planned those core fields as columns of their
own as well, and no `Description`: a required `name` column never received a
value; SEEK refuses such a Sample (`/data/attributes/name: is required`).
"""

from __future__ import annotations

import pytest
from tests.builtin_specs import builtin_only_loader

from metaseed.seek.isa_types import is_template_bound, sample_type_attribute_plans
from metaseed.seek.roles import sample_role_entities
from metaseed.seek.values import sample_data

#: Filled by the sync, not from the record's values: the chain link, the
#: protocol, and the title, which the sync takes by the profile's titling rule.
_SET_BY_THE_SYNC = {"Input", "Protocol", "Title"}


def _untagged_entities() -> list[tuple[str, str, str]]:
    """Every untagged entity a shipped profile can make a Sample Type of."""
    found = []
    for profile in builtin_only_loader().list_profiles():
        loader = builtin_only_loader(profile)
        for version in loader.list_versions(profile):
            spec = loader.load_profile(version, profile)
            found.extend(
                (profile, version, name)
                for name in sorted(sample_role_entities(spec))
                if not is_template_bound(spec.entities[name])
            )
    return found


_ENTITIES = _untagged_entities()


def test_the_profiles_that_failed_are_among_those_checked() -> None:
    assert {
        ("pride", "Sample"),
        ("ena", "Sample"),
        ("miappe", "Sample"),
    } <= {(profile, name) for profile, _version, name in _ENTITIES}


@pytest.mark.parametrize("level", ["source", "sample_collection", "assay"])
@pytest.mark.parametrize(("profile", "version", "name"), _ENTITIES)
def test_every_value_posted_has_its_column_and_every_required_column_a_value(
    profile: str, version: str, name: str, level: str
) -> None:
    entity = builtin_only_loader(profile).load_profile(version, profile).entities[name]
    plans = sample_type_attribute_plans(entity, level=level, linked=level != "source")
    filled = {field.name: "x" for field in entity.fields if not field.is_nested()}

    posted = set(sample_data(filled, route_core=True))

    columns = {plan.title for plan in plans}
    required = {plan.title for plan in plans if plan.required} - _SET_BY_THE_SYNC
    assert (posted - columns, required - posted) == (set(), set())
