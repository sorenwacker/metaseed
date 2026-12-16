"""Tests for CLI commands."""

from pathlib import Path

import yaml
from typer.testing import CliRunner

from metaseed.cli import app

runner = CliRunner()


class TestVersionCommand:
    """Tests for version command."""

    def test_version_shows_version(self) -> None:
        """Version command displays version."""
        import re

        result = runner.invoke(app, ["version"])
        assert result.exit_code == 0
        assert "metaseed" in result.stdout
        # Match version pattern: 0.1.0, 0.1.dev188, etc.
        assert re.search(r"0\.\d+(\.\d+)?(\.dev\d+)?", result.stdout)


class TestValidateCommand:
    """Tests for validate command."""

    def test_validate_valid_file(self, tmp_path: Path) -> None:
        """Validate valid YAML file."""
        content = """
unique_id: INV001
title: Test Investigation
description: A test investigation
contacts:
  - investigation_id: INV001
    name: Test Contact
studies:
  - unique_id: STU001
    investigation_id: INV001
    title: Test Study
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["validate", str(file_path), "--entity", "investigation"]
        )
        assert result.exit_code == 0
        assert "validation passed" in result.stdout.lower()

    def test_validate_missing_required_field(self, tmp_path: Path) -> None:
        """Validate file missing required field shows error."""
        content = """
unique_id: INV001
# missing title
"""
        file_path = tmp_path / "investigation.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["validate", str(file_path), "--entity", "investigation"]
        )
        assert "title" in result.stdout.lower()

    def test_validate_nonexistent_file(self) -> None:
        """Validate nonexistent file shows error."""
        result = runner.invoke(
            app, ["validate", "/nonexistent/file.yaml", "--entity", "investigation"]
        )
        assert result.exit_code == 2
        assert result.stderr is not None
        assert "file not found" in result.stderr.lower()


class TestTemplateCommand:
    """Tests for template command."""

    def test_template_to_stdout(self) -> None:
        """Generate template to stdout."""
        result = runner.invoke(app, ["template", "investigation"])
        assert result.exit_code == 0
        assert "unique_id" in result.stdout
        assert "title" in result.stdout

    def test_template_to_file(self, tmp_path: Path) -> None:
        """Generate template to file."""
        output_path = tmp_path / "template.yaml"
        result = runner.invoke(
            app, ["template", "investigation", "-o", str(output_path)]
        )
        assert result.exit_code == 0
        assert output_path.exists()
        content = output_path.read_text()
        assert "unique_id" in content
        assert "title" in content

    def test_template_json_format(self, tmp_path: Path) -> None:
        """Generate template in JSON format."""
        output_path = tmp_path / "template.json"
        result = runner.invoke(
            app,
            ["template", "investigation", "-o", str(output_path), "--format", "json"],
        )
        assert result.exit_code == 0
        content = output_path.read_text()
        assert "{" in content  # JSON has braces

    def test_template_json_omits_comment_keys(self) -> None:
        """JSON template must not contain YAML-style '# ' comment keys."""
        import json

        result = runner.invoke(app, ["template", "investigation", "--format", "json"])
        assert result.exit_code == 0
        data = json.loads(result.stdout)
        assert all(not key.startswith("# ") for key in data), data

    def test_template_yaml_keeps_optional_field_comments(self) -> None:
        """YAML template marks optional fields with a comment, not a key (#752)."""
        result = runner.invoke(app, ["template", "investigation"])
        assert result.exit_code == 0
        assert "submission_date: null  # optional" in result.stdout
        assert all(not key.startswith("#") for key in yaml.safe_load(result.stdout))


class TestConvertCommand:
    """Tests for convert command."""

    def test_convert_yaml_to_json(self, tmp_path: Path) -> None:
        """Convert YAML to JSON."""
        yaml_content = """
unique_id: INV001
title: Test Investigation
"""
        input_path = tmp_path / "input.yaml"
        input_path.write_text(yaml_content)
        output_path = tmp_path / "output.json"

        result = runner.invoke(
            app,
            ["convert", str(input_path), str(output_path), "--entity", "investigation"],
        )
        assert result.exit_code == 0
        assert output_path.exists()
        content = output_path.read_text()
        assert "{" in content
        assert "INV001" in content

    def test_convert_json_to_yaml(self, tmp_path: Path) -> None:
        """Convert JSON to YAML."""
        json_content = '{"unique_id": "INV001", "title": "Test Investigation"}'
        input_path = tmp_path / "input.json"
        input_path.write_text(json_content)
        output_path = tmp_path / "output.yaml"

        result = runner.invoke(
            app,
            ["convert", str(input_path), str(output_path), "--entity", "investigation"],
        )
        assert result.exit_code == 0
        assert output_path.exists()
        content = output_path.read_text()
        assert "{" not in content  # YAML shouldn't have braces

    def test_convert_respects_profile_option(self, tmp_path: Path) -> None:
        """convert must load the model for the requested --profile.

        Regression: the resolved profile was dropped and get_model defaulted to
        'miappe', so a non-MIAPPE --profile loaded the wrong model (or failed).
        Darwin Core's Occurrence does not exist under miappe, so a successful
        conversion proves the profile is honored (REVIEW.md high finding).
        """
        input_path = tmp_path / "occ.yaml"
        input_path.write_text("occurrenceID: OCC001\nbasisOfRecord: HumanObservation\n")
        output_path = tmp_path / "occ.json"

        result = runner.invoke(
            app,
            [
                "convert",
                str(input_path),
                str(output_path),
                "--entity",
                "Occurrence",
                "--profile",
                "darwin-core",
            ],
        )

        assert result.exit_code == 0, result.output
        assert output_path.exists()
        assert "OCC001" in output_path.read_text()


class TestEntitiesCommand:
    """Tests for entities command."""

    def test_list_entities(self) -> None:
        """List available entities."""
        result = runner.invoke(app, ["entities"])
        assert result.exit_code == 0
        assert "investigation" in result.stdout.lower()
        assert "study" in result.stdout.lower()
        assert "person" in result.stdout.lower()

    def test_list_entities_with_version(self) -> None:
        """List entities for specific version."""
        result = runner.invoke(app, ["entities", "--version", "1.1"])
        assert result.exit_code == 0
        assert "investigation" in result.stdout.lower()


class TestValidateCommandEdgeCases:
    """Edge case tests for validate command."""

    def test_validate_invalid_yaml_syntax(self, tmp_path: Path) -> None:
        """Validate file with invalid YAML syntax shows error."""
        content = """
unique_id: INV001
  bad_indent: this is invalid yaml
    nested: wrong
"""
        file_path = tmp_path / "invalid.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["validate", str(file_path), "--entity", "investigation"]
        )
        assert result.exit_code != 0

    def test_validate_empty_yaml(self, tmp_path: Path) -> None:
        """Validate empty YAML file."""
        file_path = tmp_path / "empty.yaml"
        file_path.write_text("")

        result = runner.invoke(
            app, ["validate", str(file_path), "--entity", "investigation"]
        )
        # Empty should fail validation (missing required fields)
        assert result.exit_code == 1
        assert "title: Field 'title' is required" in result.stdout

    def test_validate_invalid_entity(self, tmp_path: Path) -> None:
        """Validate with invalid entity type shows error."""
        content = "unique_id: TEST001"
        file_path = tmp_path / "test.yaml"
        file_path.write_text(content)

        result = runner.invoke(
            app, ["validate", str(file_path), "--entity", "nonexistent"]
        )
        assert result.exit_code != 0


class TestTemplateCommandEdgeCases:
    """Edge case tests for template command."""

    def test_template_invalid_entity(self) -> None:
        """Generate template for invalid entity shows error."""
        result = runner.invoke(app, ["template", "nonexistent_entity"])
        assert result.exit_code != 0

    def test_template_study(self) -> None:
        """Generate template for study entity."""
        result = runner.invoke(app, ["template", "study"])
        assert result.exit_code == 0
        assert "unique_id" in result.stdout
        assert "title" in result.stdout

    def test_template_person(self) -> None:
        """Generate template for person entity."""
        result = runner.invoke(app, ["template", "person"])
        assert result.exit_code == 0
        assert "name" in result.stdout


class TestConvertCommandEdgeCases:
    """Edge case tests for convert command."""

    def test_convert_unknown_format_uses_input_error_code(self, tmp_path: Path) -> None:
        """An unknown input format exits with the shared INPUT_ERROR code."""
        from metaseed.cli.output import ExitCode

        input_path = tmp_path / "data.txt"
        input_path.write_text("nope")
        output_path = tmp_path / "out.json"

        result = runner.invoke(
            app,
            ["convert", str(input_path), str(output_path), "--entity", "investigation"],
        )
        assert result.exit_code == ExitCode.INPUT_ERROR
        assert "Unknown input format" in result.output

    def test_convert_invalid_input(self, tmp_path: Path) -> None:
        """Convert nonexistent input file shows error."""
        output_path = tmp_path / "output.json"

        result = runner.invoke(
            app,
            [
                "convert",
                "/nonexistent/input.yaml",
                str(output_path),
                "--entity",
                "investigation",
            ],
        )
        assert result.exit_code != 0

    def test_convert_invalid_yaml(self, tmp_path: Path) -> None:
        """Convert invalid YAML shows error."""
        content = """
invalid:
  - yaml: [syntax
"""
        input_path = tmp_path / "invalid.yaml"
        input_path.write_text(content)
        output_path = tmp_path / "output.json"

        result = runner.invoke(
            app,
            ["convert", str(input_path), str(output_path), "--entity", "investigation"],
        )
        assert result.exit_code != 0

    def test_convert_invalid_entity(self, tmp_path: Path) -> None:
        """Convert with invalid entity type shows error."""
        content = "unique_id: TEST001"
        input_path = tmp_path / "test.yaml"
        input_path.write_text(content)
        output_path = tmp_path / "output.json"

        result = runner.invoke(
            app,
            ["convert", str(input_path), str(output_path), "--entity", "nonexistent"],
        )
        assert result.exit_code != 0


class TestProfileValidateActionsRunFromTheCli:
    """PX structural checks are reachable from `metaseed validate`.

    validate_submission/validate_cv existed only as library calls — per the
    project rule, a capability no interface exposes is unfinished work. The
    adapter registry now carries them as `validate` actions and the CLI runs
    every one registered for the chosen profile.
    """

    def test_the_registry_offers_validate_actions(self):
        from metaseed.adapters import actions_for_profile

        pride = actions_for_profile("pride", kind="validate")
        metabolights = actions_for_profile("metabolights", kind="validate")

        assert {a.key for a in pride} >= {"pride-submission", "pride-cv"}
        assert {a.key for a in metabolights} >= {"metabolights-cv"}

    def test_a_pride_dataset_without_files_fails_the_submission_rules(self, tmp_path):
        import yaml as yaml_module

        from metaseed.cli.app import app

        dataset = {
            "project_title": "A title long enough to pass the check",
            "project_description": "A description long enough to pass it too",
            "sample_processing_protocol": "Long enough processing protocol text",
            "data_processing_protocol": "Long enough data protocol text here",
            "submission_type": "COMPLETE",
            "files": [],
        }
        path = tmp_path / "dataset.yaml"
        path.write_text(yaml_module.safe_dump(dataset))

        result = runner.invoke(
            app,
            [
                "validate",
                str(path),
                "--entity",
                "Dataset",
                "--profile",
                "pride",
                "--version",
                "1.0",
            ],
        )

        assert result.exit_code != 0
        assert "RAW" in result.output


def test_validate_reports_an_unknown_entity_without_a_traceback(tmp_path):
    """An unknown entity name is the caller's mistake, reported cleanly.

    validate() raises SpecLoadError for an entity found nowhere; the CLI let
    it escape as a traceback while sibling commands catch it and exit with a
    clear message.
    """
    from metaseed.cli.app import app

    path = tmp_path / "data.yaml"
    path.write_text("title: T\n")

    result = runner.invoke(app, ["validate", str(path), "--entity", "nope"])

    assert result.exit_code != 0
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert "nope" in result.output
