"""Regression tests: rule-level constraints (enum/pattern/range) are enforced.

Guards the critical bug where a constraint declared on a ``validation_rule`` (not
on the field's own ``constraints``) was silently dropped, so out-of-range and
out-of-vocabulary values validated as clean. The fix mirrors rule constraints onto
the field at load time (``specs.loader._merge_rule_constraints_into_fields``), so
the generated Pydantic model enforces them. Before the fix every assertion below
that expects an error returned zero errors.
"""

from __future__ import annotations

from metaseed.specs.loader import SpecLoader
from metaseed.validators.api import validate_entity


def _miappe(data: dict, entity: str) -> list:
    return validate_entity(data, entity, version="1.2", profile="miappe")


class TestRuleRangeEnforced:
    def test_altitude_above_max_rejected(self):
        # altitude_range rule: -500..9000, declared on the rule not the field.
        errs = _miappe(
            {
                "unique_id": "S1",
                "title": "t",
                "investigation_id": "INV1",
                "altitude": 999999.0,
            },
            "Study",
        )
        assert errs, "altitude 999999 must be rejected"

    def test_altitude_below_min_rejected(self):
        errs = _miappe(
            {
                "unique_id": "S2",
                "title": "t",
                "investigation_id": "INV1",
                "altitude": -9999.0,
            },
            "Study",
        )
        assert errs

    def test_altitude_in_range_passes(self):
        errs = _miappe(
            {
                "unique_id": "S3",
                "title": "t",
                "investigation_id": "INV1",
                "altitude": 1200.0,
            },
            "Study",
        )
        assert errs == []


class TestRuleEnumEnforced:
    def test_bad_enum_rejected(self):
        errs = _miappe(
            {"unique_id": "OU1", "study_id": "S1", "observation_unit_type": "GARBAGE"},
            "ObservationUnit",
        )
        assert errs, "observation_unit_type 'GARBAGE' must be rejected"

    def test_valid_enum_passes(self):
        errs = _miappe(
            {"unique_id": "OU2", "study_id": "S1", "observation_unit_type": "plant"},
            "ObservationUnit",
        )
        assert errs == []

    def test_enum_enforced_in_another_profile(self):
        # Breadth: ENA library_strategy enum is declared on a rule, not the field.
        errs = validate_entity(
            {"library_strategy": "NOTREAL"}, "Experiment", version="1.0", profile="ena"
        )
        assert any("library_strategy" in e.field or "WGS" in e.message for e in errs), (
            "ENA library_strategy enum must be enforced"
        )


class TestFieldConstraintStillWins:
    def test_field_level_constraint_not_clobbered(self):
        # latitude declares its -90..90 range on the FIELD; the loader merge must
        # leave it intact (field-level wins on conflict).
        errs = _miappe(
            {
                "unique_id": "S4",
                "title": "t",
                "investigation_id": "INV1",
                "latitude": 500.0,
                "longitude": 10.0,
            },
            "Study",
        )
        assert any("90" in e.message or "latitude" in e.field for e in errs)


class TestLoaderMerge:
    def test_rule_constraints_copied_onto_field(self):
        study = SpecLoader(profile="miappe").load_entity("Study", "1.2")
        altitude = next(f for f in study.fields if f.name == "altitude")
        assert altitude.constraints is not None
        assert altitude.constraints.minimum == -500
        assert altitude.constraints.maximum == 9000

    def test_field_own_constraint_preserved(self):
        study = SpecLoader(profile="miappe").load_entity("Study", "1.2")
        latitude = next(f for f in study.fields if f.name == "latitude")
        assert latitude.constraints is not None
        # latitude's own field-level range is unchanged.
        assert latitude.constraints.minimum == -90
        assert latitude.constraints.maximum == 90


class TestEveryReaderComparesEntityNamesOneWay:
    """Review finding 34: the merge matched ``applies_to`` by its own normaliser.

    It ignored case and underscores but not hyphens, while the engine
    (``applies_to_entity``) ignores all three. A rule ``applies_to:
    [sample-type]`` with a ``pattern`` therefore applied to ``SampleType`` for
    the engine, which leaves the four field constraints to Pydantic, but was
    never copied onto the field, so no value was checked against it.
    """

    PROFILE = """\
spec_version: '0.1'
version: '1.0'
name: test-hyphenated-applies-to
display_name: Hyphenated applies_to
description: A rule naming its entity with a hyphen.
root_entity: SampleType
entities:
  SampleType:
    description: A sample type.
    fields:
      - name: code
        type: string
        is_identifier: true
validation_rules:
  - name: code_pattern
    applies_to: [sample-type]
    field: code
    pattern: "^x+$"
"""

    def test_a_hyphenated_rule_constraint_is_enforced(self, tmp_path):
        from metaseed import MetaseedClient

        path = tmp_path / "profile.yaml"
        path.write_text(self.PROFILE)
        client = MetaseedClient.from_yaml(path)
        client.create_entity("SampleType", {"code": "not-x"}, skip_validation=True)

        issues = client.validate().issues

        assert [i.field for i in issues] == ["code"], issues

    #: The body of ``schema.comparable_entity_name``, the one line allowed to normalise.
    THE_NORMALISER = 'return name.lower().replace("_", "").replace("-", "")'

    def test_entity_names_are_normalised_in_one_place(self):
        """``comparable_entity_name`` is the one home of the normalisation."""
        import re
        from pathlib import Path

        src = Path(__file__).resolve().parents[2] / "src" / "metaseed"
        pattern = re.compile(
            r'lower\(\)\.replace\("_", ""\)|replace\("_", ""\)\.lower\(\)'
        )
        offenders = [
            f"{path.relative_to(src)}:{number}"
            for path in sorted(src.rglob("*.py"))
            for number, line in enumerate(path.read_text().splitlines(), 1)
            if pattern.search(line) and line.strip() != self.THE_NORMALISER
        ]
        assert not offenders, f"entity names normalised outside schema.py: {offenders}"

    def test_from_yaml_opens_a_linkml_profile(self, tmp_path):
        """``from_yaml`` read only metaseed's format: no shipped profile opened."""
        from metaseed import MetaseedClient
        from metaseed.specs.linkml import to_linkml_yaml
        from metaseed.specs.schema import ProfileSpec
        from metaseed.specs.spec_yaml import load_spec_yaml

        spec = ProfileSpec.model_validate(load_spec_yaml(self.PROFILE))
        path = tmp_path / "profile.linkml.yaml"
        path.write_text(to_linkml_yaml(spec))

        client = MetaseedClient.from_yaml(path)

        assert client.profile == "test-hyphenated-applies-to"
