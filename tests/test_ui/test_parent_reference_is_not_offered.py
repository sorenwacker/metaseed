"""A record's parent link is found by what it references, never by its name (260816, #879).

The forms once guessed the field naming the parent with a string heuristic,
`f"{parent.lower()}_id"` and two variants. It matched only single-word parents
with an `_id` suffix, so:

- `ObservationUnit` produced `observationunit_id`, but MIAPPE declares
  `observation_unit_id`;
- ENA names every reference `_ref` (`Experiment.study_ref`), which the suffix
  list did not cover at all.

`EntityHelper.parent_links` reads the profile's `reference:` declarations; the
engine asks it, and the forms and the tables ask `MetaseedClient.parent_links`,
which answers from it.
"""

from __future__ import annotations

from metaseed import MetaseedClient


def _links(profile: str, version: str, entity: str, parent: str) -> dict[str, str]:
    return MetaseedClient(profile, version).parent_links(entity, parent)


def test_a_multi_word_parent_is_found() -> None:
    """MIAPPE: `observation_unit_id`, not `observationunit_id`."""
    assert "observation_unit_id" in _links("miappe", "1.2", "Sample", "ObservationUnit")


def test_a_ref_suffixed_reference_is_found() -> None:
    """ENA names references `_ref`, which the suffix list never covered."""
    assert "study_ref" in _links("ena", "1.0", "Experiment", "Study")


def test_a_reference_to_a_different_entity_is_not_a_parent_link() -> None:
    """Only the parent's own reference is the link; others are the user's to fill."""
    assert "sample_ref" not in _links("ena", "1.0", "Experiment", "Study")


def test_a_generated_back_reference_is_named_the_way_profiles_name_them() -> None:
    """The spec builder authors the field, so it decides the convention.

    It named the field `f"{entity.lower()}_id"`, which for a multi-word entity
    is not the snake_case every shipped profile uses — a generated profile got
    `observationunit_id` where MIAPPE has `observation_unit_id`. The reference
    is declared either way, so nothing broke; it simply produced profiles that
    do not read like the ones they sit beside.
    """
    from metaseed.specs.builder import SpecBuilder
    from metaseed.specs.schema import ProfileSpec

    builder = SpecBuilder(ProfileSpec(name="naming_probe", version="1.0"))
    builder.add_entity("ObservationUnit")
    builder.add_entity("Sample")
    builder.add_field("ObservationUnit", "samples", "list", items="Sample")

    names = [f.name for f in builder.spec.entities["Sample"].fields]

    assert "observation_unit_id" in names, names
