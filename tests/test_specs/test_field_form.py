"""Tests for the shared field-form -> FieldSpec attributes mapping (FieldForm)."""

from metaseed.specs.field_form import FieldForm
from metaseed.specs.schema import FieldSpec, FieldType


def _field(form: FieldForm) -> FieldSpec:
    return FieldSpec.model_validate(form.attributes())


def test_attributes_populate_scalars_and_constraints() -> None:
    field = _field(
        FieldForm(
            name="  latitude  ",
            field_type="float",
            required=True,
            description=" the latitude ",
            ontology_term=" ENVO:1 ",
            ontologies="envo, pato\ngo",
            codename=" lat ",
            minimum="-90",
            maximum="90",
            pattern=r"\d+",
        )
    )

    assert field.name == "latitude"
    assert field.type is FieldType.FLOAT
    assert field.required is True
    assert field.description == "the latitude"
    assert field.ontology_term == "ENVO:1"
    assert field.ontologies == ["envo", "pato", "go"]
    assert field.codename == "lat"
    assert field.constraints is not None
    assert field.constraints.minimum == -90.0
    assert field.constraints.maximum == 90.0
    assert field.constraints.pattern == r"\d+"


def test_markers_are_mapped_including_owns_and_tier() -> None:
    field = _field(
        FieldForm(
            name="studies",
            field_type="list",
            items="Study",
            owns=True,
            tier="required",
            label="Studies",
            unit="count",
            example="STU-1",
            options="a, b ,c",
        )
    )

    assert field.owns is True
    assert field.tier == "required"
    assert field.label == "Studies"
    assert field.unit == "count"
    assert field.example == "STU-1"
    assert field.options == ["a", "b", "c"]


def test_unset_markers_normalize_to_none() -> None:
    # Booleans off and empty strings must drop to None, not False/"".
    field = _field(FieldForm(name="x", field_type="string"))
    assert field.owns is None
    assert field.is_identifier is None
    assert field.is_label is None
    assert field.tier is None
    assert field.label is None
    assert field.options is None
    assert field.constraints is None


def test_invalid_tier_is_dropped() -> None:
    field = _field(FieldForm(name="x", tier="bogus"))
    assert field.tier is None


def test_unparseable_numeric_constraint_is_dropped_not_raised() -> None:
    # A typo in a numeric constraint must not crash the whole field save; the bad
    # value is dropped while valid ones are kept.
    field = _field(
        FieldForm(name="x", min_length="abc", max_length="10", minimum="oops")
    )
    assert field.constraints is not None
    assert field.constraints.min_length is None
    assert field.constraints.max_length == 10
    assert field.constraints.minimum is None


def test_all_unparseable_constraints_yield_no_constraints() -> None:
    field = _field(FieldForm(name="x", min_length="abc", minimum="nope"))
    assert field.constraints is None
