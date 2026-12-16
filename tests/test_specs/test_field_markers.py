"""#210: the declarative field markers are reachable, and weak identity is reported.

Two halves, both at the engine level (the MCP surface is pinned in
tests/test_agent/test_mcp_spec_builder.py):

* ``FIELD_MARKER_NAMES`` / ``normalize_markers`` / ``validate_marker_values`` --
  the shared vocabulary an adapter mirrors instead of hardcoding marker names.
* ``SpecBuilder.warnings()`` -- the advisory that an entity's identifier is being
  inferred positionally onto an optional free-text field.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from metaseed.specs.builder import (
    FIELD_MARKER_NAMES,
    SpecBuilder,
    normalize_markers,
    validate_marker_values,
)
from metaseed.specs.schema import FieldSpec
from tests.builtin_specs import read_profile_file, shipped_profile_files

_CORE_ARGUMENTS = {
    "name",
    "type",
    "required",
    "description",
    "items",
    "ontology_term",
    "reference",
    "parent_ref",
    "constraints",
}


class TestMarkerVocabulary:
    """The marker names are derived from the schema, not restated."""

    def test_covers_every_non_core_fieldspec_attribute(self) -> None:
        """A new FieldSpec attribute joins the markers without a second edit."""
        assert set(FIELD_MARKER_NAMES) == set(FieldSpec.model_fields) - _CORE_ARGUMENTS

    def test_no_core_authoring_argument_is_a_marker(self) -> None:
        assert set(FIELD_MARKER_NAMES).isdisjoint(_CORE_ARGUMENTS)

    def test_declared_identity_markers_are_present(self) -> None:
        """The markers issue #210 was filed about are in the set."""
        for name in ("is_identifier", "is_label", "owns", "tier", "options"):
            assert name in FIELD_MARKER_NAMES


class TestNormalizeMarkers:
    def test_omitted_marker_is_dropped(self) -> None:
        """None means 'not supplied', so the key must not reach update_field."""
        assert normalize_markers({"unit": None, "is_identifier": None}) == {}

    @pytest.mark.parametrize("empty", [False, "", []])
    def test_explicit_empty_value_unsets_the_marker(self, empty: object) -> None:
        """The empty value is the removal request; it must survive as None."""
        assert normalize_markers({"unit": empty}) == {"unit": None}

    def test_real_values_pass_through(self) -> None:
        assert normalize_markers(
            {"is_identifier": True, "unit": "cm", "options": ["a"]}
        ) == {"is_identifier": True, "unit": "cm", "options": ["a"]}

    def test_zero_is_a_value_not_an_empty(self) -> None:
        """0 == False in Python; a numeric example of 0 must not read as 'unset'."""
        assert normalize_markers({"example": 0}) == {"example": 0}


class TestValidateMarkerValues:
    def test_accepts_valid_values(self) -> None:
        assert validate_marker_values({"tier": "recommended"}) is None

    def test_rejects_a_bad_tier_naming_the_options(self) -> None:
        error = validate_marker_values({"tier": "mandatory"})
        assert error is not None
        assert "tier" in error

    def test_rejects_an_unknown_marker_name(self) -> None:
        error = validate_marker_values({"is_identifer": True})
        assert error is not None
        assert "is_identifer" in error


def _weak_draft(**marker: object) -> SpecBuilder:
    """A draft whose Assay identifier is inferred onto an optional free-text field."""
    builder = SpecBuilder.empty("p", "1.0")
    builder.add_entity("Assay")
    builder.add_field("Assay", "variable_name", "string", example="leaf area", **marker)
    builder.set_root_entity("Assay")
    return builder


class TestMissingExampleWarning:
    """Every value field carries an example; a draft is told which do not."""

    def test_names_the_entity_and_the_fields_without_one(self) -> None:
        builder = SpecBuilder.empty("p", "1.0")
        builder.add_entity("Assay")
        builder.add_field("Assay", "title", "string")
        builder.add_field("Assay", "measured_on", "date", example="2024-03-15")
        builder.add_field("Assay", "replicates", "integer")
        builder.set_root_entity("Assay")

        [warning] = [w for w in builder.warnings() if "example" in w]

        assert warning.startswith("Assay: no example on title, replicates")
        assert "measured_on" not in warning

    def test_silent_when_every_value_field_has_one(self) -> None:
        assert _weak_draft(is_identifier=True).warnings() == []

    def test_a_field_nesting_another_entity_needs_none(self) -> None:
        builder = SpecBuilder.empty("p", "1.0")
        builder.add_entity("Study")
        builder.add_entity("Assay")
        builder.add_field("Study", "assays", "list", items="Assay")
        builder.set_root_entity("Study")

        assert not any("assays" in w for w in builder.warnings())


class TestWeakInferredIdentifierWarning:
    def test_fires_on_an_optional_free_text_inferred_identifier(self) -> None:
        warnings = _weak_draft().warnings()

        assert len(warnings) == 1
        assert "Assay" in warnings[0]
        assert "variable_name" in warnings[0]
        assert "is_identifier" in warnings[0]

    def test_silent_when_the_identifier_is_declared(self) -> None:
        assert _weak_draft(is_identifier=True).warnings() == []

    def test_silent_when_the_inferred_field_is_required(self) -> None:
        assert _weak_draft(required=True).warnings() == []

    def test_silent_when_the_inferred_field_is_not_text(self) -> None:
        builder = SpecBuilder.empty("p", "1.0")
        builder.add_entity("Assay")
        builder.add_field("Assay", "measured_on", "date", example="2024-03-15")
        assert builder.warnings() == []

    @pytest.mark.parametrize(
        "narrowing",
        [
            {"constraints": {"enum": ["a", "b"]}},
            {"unique_within": "global"},
        ],
    )
    def test_silent_when_the_value_shape_is_pinned(
        self, narrowing: dict[str, object]
    ) -> None:
        assert _weak_draft(**narrowing).warnings() == []

    @pytest.mark.parametrize(
        "field_name", ["id", "sample_id", "locationID", "database_identifier"]
    )
    def test_silent_when_the_field_name_states_it_is_an_identifier(
        self, field_name: str
    ) -> None:
        builder = SpecBuilder.empty("p", "1.0")
        builder.add_entity("Assay")
        builder.add_field("Assay", field_name, "string", example="a-1")
        assert builder.warnings() == []

    def test_a_label_shaped_name_is_not_exempt(self) -> None:
        """`name`/`title` state a display label, which is not an identity claim."""
        builder = SpecBuilder.empty("p", "1.0")
        builder.add_entity("Assay")
        builder.add_field("Assay", "title", "string", example="Leaf area")
        assert len(builder.warnings()) == 1

    def test_a_parent_reference_is_skipped_like_the_facade_skips_it(self) -> None:
        """Inference must match EntityHelper.identifier_field: references do not count."""
        builder = SpecBuilder.empty("p", "1.0")
        builder.add_entity("Study")
        builder.add_entity("Assay")
        builder.add_field(
            "Assay", "study_id", "string", reference="Study.identifier", example="S-1"
        )
        builder.add_field("Assay", "variable_name", "string", example="leaf area")

        warnings = builder.warnings()

        assert len(warnings) == 1
        assert "variable_name" in warnings[0]
        assert "study_id" not in warnings[0]

    def test_warnings_are_not_validation_issues(self) -> None:
        """The documented `validate()` return shape must not absorb advisories."""
        builder = _weak_draft()
        assert builder.validate() == []
        assert builder.warnings() != []


def _shipped_profiles() -> list[tuple[str, Path]]:
    return [(f"{p.parts[-3]}/{p.parts[-2]}", p) for p in shipped_profile_files()]


_SHIPPED = _shipped_profiles()

# Recorded state of every shipped profile under the rule. The one left is not an
# oversight: PRIDE Publication is identified by its doi, which is a different
# field from the one inference picks and so cannot move before a MAJOR version.
_EXPECTED_WARNING_TARGETS: dict[str, set[str]] = {
    "pride/1.0": {"Publication.title"},
}

# A declared identifier other than the field inference picks re-keys every
# dataset written before the declaration, so it is allowed only where no such
# dataset can exist. Each one here says why.
_FIRST_VERSION = "declared in the first version metaseed shipped"
_IDENTIFIER_DIFFERS_FROM_INFERENCE: dict[tuple[str, str], str] = {
    ("pride/2.0", "Publication"): "a MAJOR version; pride/1.0 keeps title",
    ("health-ri-core/2.0", "Dataset"): _FIRST_VERSION,
    ("health-ri-core/2.0", "DataService"): _FIRST_VERSION,
    ("health-ri-core/2.0", "Kind"): _FIRST_VERSION,
    ("health-ri-core/2.0", "Agent"): _FIRST_VERSION,
    ("health-ri-core/2.0", "QualityCertificate"): _FIRST_VERSION,
    ("health-ri-core/2.0", "Checksum"): _FIRST_VERSION,
    # #143 (#152): inference resolved these to a nested model, not a scalar,
    # so no dataset was keyed by what inference gave.
    ("isa/1.0", "ParameterValue"): "#143",
    ("isa/1.0", "FactorValue"): "#143",
    ("isa/1.0", "Characteristic"): "#143",
}


def _declared_identifiers() -> list[tuple[str, str, str, str | None]]:
    """(profile, entity, declared field, field inference picks) for every
    entity of a shipped profile that declares its identifier."""
    found = []
    for label, path in _SHIPPED:
        for entity_name, entity in read_profile_file(path).entities.items():
            declared = [f.name for f in entity.fields if f.is_identifier]
            if declared:
                inferred = next(
                    (f.name for f in entity.fields if not f.reference), None
                )
                found.append((label, entity_name, declared[0], inferred))
    return found


_DECLARED = _declared_identifiers()


@pytest.mark.parametrize(
    ("label", "entity_name", "declared", "inferred"),
    _DECLARED,
    ids=[f"{label}:{entity}" for label, entity, _, _ in _DECLARED],
)
def test_a_declared_identifier_is_the_one_inference_would_pick(
    label: str, entity_name: str, declared: str, inferred: str | None
) -> None:
    """Recording an inference, not overriding it.

    This ran once per profile and looped over a table that named one entity, so
    for every other profile it checked nothing.
    """
    if (label, entity_name) in _IDENTIFIER_DIFFERS_FROM_INFERENCE:
        assert declared != inferred, (
            f"{label} {entity_name} now declares what inference picks; remove "
            "it from _IDENTIFIER_DIFFERS_FROM_INFERENCE"
        )
    else:
        assert declared == inferred, (
            f"{label} {entity_name}: declaring {declared!r} moves the identifier "
            f"off {inferred!r}, which re-keys existing data"
        )


def test_every_listed_difference_is_a_declared_identifier() -> None:
    declared = {(label, entity) for label, entity, _, _ in _DECLARED}

    assert set(_IDENTIFIER_DIFFERS_FROM_INFERENCE) <= declared


@pytest.mark.parametrize(
    ("label", "path"), _SHIPPED, ids=[label for label, _ in _SHIPPED]
)
def test_shipped_profile_has_no_blocking_issue(label: str, path: Path) -> None:
    """The advisory must never make a shipped profile invalid."""
    spec = read_profile_file(path)
    assert SpecBuilder(spec).validate() == []


@pytest.mark.parametrize(
    ("label", "path"), _SHIPPED, ids=[label for label, _ in _SHIPPED]
)
def test_shipped_profile_warnings_are_the_recorded_ones(label: str, path: Path) -> None:
    """Pins the advisory across all ten so a profile edit cannot add one unnoticed."""
    spec = read_profile_file(path)
    warnings = SpecBuilder(spec).warnings()

    expected = _EXPECTED_WARNING_TARGETS.get(label, set())
    assert len(warnings) == len(expected)
    for target in expected:
        entity, field = target.split(".")
        assert any(
            w.startswith(f"{entity}:") and f"'{field}'" in w for w in warnings
        ), f"{label}: expected a warning for {target}, got {warnings}"
