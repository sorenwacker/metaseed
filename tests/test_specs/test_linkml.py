"""Profiles convert to LinkML and back without losing anything (#471, steps 1 and 2).

See docs/architecture/linkml.md.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from metaseed.specs.linkml import from_linkml, to_linkml
from metaseed.specs.schema import ProfileSpec
from tests.builtin_specs import builtin_only_loader, shipped_profiles

SHIPPED = shipped_profiles()


def _spec(profile: str, version: str) -> ProfileSpec:
    return builtin_only_loader(profile).load_profile(version, profile)


def test_every_shipped_profile_is_covered() -> None:
    assert len(SHIPPED) >= 17


@pytest.mark.parametrize(("profile", "version"), SHIPPED)
def test_the_round_trip_is_lossless(profile: str, version: str) -> None:
    spec = _spec(profile, version)

    schema = to_linkml(spec)
    again = from_linkml(yaml.safe_load(yaml.safe_dump(schema, sort_keys=False)))

    assert again == spec


@pytest.mark.parametrize(("profile", "version"), SHIPPED)
def test_the_schema_is_valid_linkml(profile: str, version: str, tmp_path: Path) -> None:
    from linkml.generators.jsonschemagen import JsonSchemaGenerator
    from linkml.generators.shaclgen import ShaclGenerator
    from linkml_runtime.utils.schemaview import SchemaView

    path = tmp_path / f"{profile}.yaml"
    path.write_text(yaml.safe_dump(to_linkml(_spec(profile, version)), sort_keys=False))

    view = SchemaView(str(path))
    spec = _spec(profile, version)
    assert set(spec.entities) <= set(view.all_classes())
    assert JsonSchemaGenerator(str(path)).serialize()
    assert ShaclGenerator(str(path)).serialize()


class TestTheMapping:
    """What a LinkML tool reads natively, not only what round-trips."""

    def test_entities_are_classes_with_their_fields_in_order(self) -> None:
        spec = _spec("miappe", "1.2")
        schema = to_linkml(spec)

        investigation = schema["classes"]["Investigation"]
        assert list(investigation["attributes"]) == [
            f.name for f in spec.entities["Investigation"].fields
        ]
        assert investigation.get("tree_root") is True

    def test_types_requiredness_and_terms_are_native(self) -> None:
        spec = _spec("miappe", "1.2")
        schema = to_linkml(spec)
        field = next(f for f in spec.entities["Investigation"].fields if f.required)

        slot = schema["classes"]["Investigation"]["attributes"][field.name]
        assert slot["required"] is True
        assert slot["range"] in {"string", "date", "uri", "uriorcurie", "integer"}

    def test_a_nested_list_is_an_inlined_multivalued_class(self) -> None:
        spec = _spec("miappe", "1.2")
        schema = to_linkml(spec)
        nested = next(
            f
            for f in spec.entities["Investigation"].fields
            if f.type == "list" and f.items in spec.entities
        )

        slot = schema["classes"]["Investigation"]["attributes"][nested.name]
        assert slot["multivalued"] is True
        assert slot["range"] == nested.items
        assert slot["inlined_as_list"] is True

    def test_what_linkml_cannot_hold_is_an_annotation(self) -> None:
        spec = _spec("health-ri-core", "2.0")
        field = next(
            f for e in spec.entities.values() for f in e.fields if f.tier is not None
        )
        owner = next(n for n, e in spec.entities.items() if field in e.fields)

        slot = to_linkml(spec)["classes"][owner]["attributes"][field.name]
        assert slot["annotations"]["metaseed_tier"] == field.tier


def test_the_command_line_writes_the_schema() -> None:
    from typer.testing import CliRunner

    from metaseed.cli import app

    result = CliRunner().invoke(
        app, ["profile", "linkml", "--profile", "isa", "--version", "1.0"]
    )

    assert result.exit_code == 0, result.output
    schema = yaml.safe_load(result.stdout)
    assert schema["id"] == "urn:metaseed:profile:isa:1.0"
    assert from_linkml(schema) == _spec("isa", "1.0")


class TestTheAnnotationsAreReadable:
    """Profile authors edit these files; annotation values are plain YAML."""

    def test_the_schema_says_its_annotations_are_plain(self) -> None:
        schema = to_linkml(_spec("isa", "1.0"))

        assert schema["annotations"]["metaseed_annotations"] == "plain"

    def test_a_mapping_or_list_sits_under_value(self) -> None:
        schema = to_linkml(_spec("miappe", "1.2"))

        rules = schema["annotations"]["metaseed_validation_rules"]
        assert isinstance(rules, dict) and isinstance(rules["value"], list)
        assert rules["value"][0]["name"]

    def test_a_schema_written_by_0_76_still_reads(self) -> None:
        """Before the marker every value was JSON text."""
        import json

        spec = _spec("health-ri-core", "2.0")
        schema = to_linkml(spec)

        def as_json(annotations: dict) -> dict:
            return {
                tag: json.dumps(v["value"] if isinstance(v, dict) else v)
                for tag, v in annotations.items()
                if tag != "metaseed_annotations"
            }

        schema["annotations"] = as_json(schema["annotations"])
        for cls in schema["classes"].values():
            if "annotations" in cls:
                cls["annotations"] = as_json(cls["annotations"])
            for slot in cls["attributes"].values():
                if "annotations" in slot:
                    slot["annotations"] = as_json(slot["annotations"])

        assert from_linkml(schema) == spec


def test_a_rule_is_written_without_its_unset_keys() -> None:
    rules = to_linkml(_spec("miappe", "1.2"))["annotations"][
        "metaseed_validation_rules"
    ]["value"]

    coordinate = next(r for r in rules if r["name"] == "coordinate_pair")
    assert "message" not in coordinate
    assert None not in coordinate.values()


@pytest.mark.parametrize(("profile", "version"), SHIPPED)
def test_a_document_in_either_format_reads_as_the_profile(
    profile: str, version: str
) -> None:
    """What the spec builder's import and the hub's API read, whichever format was sent."""
    from metaseed.specs.linkml import profile_from_document, to_linkml_yaml

    spec = builtin_only_loader(profile).load_profile(version, profile)

    assert profile_from_document(yaml.safe_load(to_linkml_yaml(spec))) == spec
    assert profile_from_document(spec.model_dump(mode="json")) == spec


def test_a_document_that_is_neither_format_is_refused() -> None:
    from metaseed.specs.linkml import profile_from_document

    with pytest.raises(ValueError, match="LinkML"):
        profile_from_document({"classes": {"A": {"attributes": "not a mapping"}}})
