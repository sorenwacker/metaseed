"""A condition rule names only fields its entities define (#476).

A presence condition is evaluated by field presence, and a field the entity does
not define is always absent. ISA's ``(first_name AND last_name) OR name`` on a
``Person`` without ``name`` always demanded both names; MIAPPE's coordinate pair
on a ``BiologicalMaterial`` without ``latitude`` always passed. Such a rule is
refused at load, as a predicate naming an undeclared field is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from metaseed.specs.builder import SpecBuilder
from metaseed.specs.linkml import profile_condition_issues
from metaseed.specs.loader import SpecLoader, SpecLoadError
from tests.builtin_specs import read_profile_file, shipped_profile_files


def _profile(condition: str, applies_to: Any = None) -> dict[str, Any]:
    """A two-entity profile with one presence rule on the person."""
    return {
        "spec_version": "0.7",
        "name": "test-conditions",
        "version": "1.0",
        "display_name": "Test Conditions",
        "root_entity": "Study",
        "entities": {
            "Study": {
                "fields": [
                    {"name": "title", "type": "string", "example": "Test Study"},
                    {"name": "people", "type": "list", "items": "Person"},
                ]
            },
            "Person": {
                "fields": [
                    {"name": "first_name", "type": "string", "example": "Test"},
                    {"name": "last_name", "type": "string", "example": "Person"},
                ]
            },
        },
        "validation_rules": [
            {
                "name": "person_name_required",
                "applies_to": ["Person"] if applies_to is None else applies_to,
                "condition": condition,
            }
        ],
    }


@pytest.fixture
def specs_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A user specs directory this test owns, so nothing touches the real one."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    directory = tmp_path / "metaseed" / "specs" / "test-conditions" / "1.0"
    directory.mkdir(parents=True)
    return directory


def _write(specs_dir: Path, profile: dict[str, Any]) -> None:
    (specs_dir / "profile.yaml").write_text(yaml.safe_dump(profile, sort_keys=False))


class TestWhatTheLoaderRefuses:
    def test_a_condition_field_the_entity_does_not_define(
        self, specs_dir: Path
    ) -> None:
        _write(specs_dir, _profile("(first_name AND last_name) OR name"))

        with pytest.raises(SpecLoadError) as caught:
            SpecLoader().load_profile("1.0", "test-conditions")

        message = str(caught.value)
        assert "person_name_required" in message
        assert "Person" in message
        assert "'name'" in message

    def test_an_entity_named_in_another_spelling_is_checked(
        self, specs_dir: Path
    ) -> None:
        """The engine matches ``person`` to ``Person``; so does the check."""
        _write(specs_dir, _profile("first_name OR name", applies_to=["person"]))

        with pytest.raises(SpecLoadError) as caught:
            SpecLoader().load_profile("1.0", "test-conditions")

        assert "'name'" in str(caught.value)

    def test_a_condition_over_defined_fields_loads(self, specs_dir: Path) -> None:
        _write(specs_dir, _profile("first_name AND last_name"))

        profile = SpecLoader().load_profile("1.0", "test-conditions")

        assert profile.validation_rules[0].condition == "first_name AND last_name"

    def test_a_rule_for_all_entities_is_not_checked(self, specs_dir: Path) -> None:
        """``all`` applies to whichever entities carry the fields; Study has none."""
        _write(specs_dir, _profile("first_name AND last_name", applies_to="all"))

        profile = SpecLoader().load_profile("1.0", "test-conditions")

        assert profile.validation_rules[0].applies_to == "all"


class TestWhatTheDraftEditorReports:
    def test_spec_validate_lists_the_same_problem(self) -> None:
        builder = SpecBuilder.from_yaml(
            yaml.safe_dump(_profile("(first_name AND last_name) OR name"))
        )

        issues = builder.validate()

        assert any(
            "person_name_required" in issue and "'name'" in issue for issue in issues
        )


@pytest.mark.parametrize(
    "path",
    shipped_profile_files(),
    ids=lambda p: f"{p.parent.parent.name}-{p.parent.name}",
)
def test_no_shipped_condition_names_a_field_its_entity_lacks(path: Path) -> None:
    """Read as written, so the profile is checked even if the loader is not."""
    assert profile_condition_issues(read_profile_file(path)) == []


class TestTheCorrectedShippedRule:
    """ISA's rule decides what it decided before the dead alternative went."""

    def _person_errors(self, record: dict[str, Any]) -> list[str]:
        from metaseed.validators.engine import build_engine_for_entity
        from tests.builtin_specs import builtin_only_loader

        loader = builtin_only_loader("isa")
        engine = build_engine_for_entity(
            "Person",
            loader.load_entity("Person", "1.0", "isa"),
            loader.load_profile("1.0", "isa"),
        )
        return [e.rule for e in engine.validate(record)]

    def test_isa_still_demands_both_names(self) -> None:
        assert "person_name_required" in self._person_errors({"first_name": "Test"})

    def test_isa_accepts_both_names(self) -> None:
        errors = self._person_errors({"first_name": "Test", "last_name": "Person"})

        assert "person_name_required" not in errors
