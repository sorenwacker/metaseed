"""Tests for metaseed.cli.commands.example."""

import json

import yaml
from typer.testing import CliRunner

from metaseed.cli.commands.example import export_example

runner = CliRunner()


class TestExportExampleCommand:
    """Test export_example CLI command using Typer testing."""

    def test_list_examples(self):
        """Lists available examples when called with --list."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        result = runner.invoke(app, ["--list"])

        # Should not error
        assert result.exit_code == 0
        assert "Available example datasets" in result.stdout

    def test_list_examples_without_profile(self):
        """Lists examples when called without arguments."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        result = runner.invoke(app, [])

        assert result.exit_code == 0
        assert "Available example datasets" in result.stdout

    def test_export_to_yaml(self, tmp_path):
        """Exports example to YAML file."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        output_path = tmp_path / "out.yaml"
        result = runner.invoke(app, ["miappe/1.1", "-o", str(output_path)])

        assert result.exit_code == 0
        assert output_path.exists()

        # Verify it's valid YAML
        data = yaml.safe_load(output_path.read_text())
        assert data is not None

    def test_export_to_json(self, tmp_path):
        """Exports example to JSON file."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        output_path = tmp_path / "out.json"
        result = runner.invoke(app, ["miappe/1.1", "-o", str(output_path)])

        assert result.exit_code == 0
        assert output_path.exists()

        # Verify it's valid JSON
        data = json.loads(output_path.read_text())
        assert data is not None

    def test_print_yaml_to_stdout(self, capsys):
        """Prints YAML to stdout when no output specified."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        result = runner.invoke(app, ["miappe/1.1"])

        assert result.exit_code == 0
        # Should contain YAML content
        assert "unique_id:" in result.stdout or "title:" in result.stdout

    def test_invalid_profile_error(self):
        """Reports error for unknown profile."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        result = runner.invoke(app, ["nonexistent-profile"])

        assert result.exit_code != 0

    def test_invalid_output_format_error(self, tmp_path):
        """Reports error for unsupported output format."""
        import typer

        app = typer.Typer()
        app.command()(export_example)

        output_path = tmp_path / "out.txt"
        result = runner.invoke(app, ["miappe/1.1", "-o", str(output_path)])

        assert result.exit_code != 0
        # Error message may be in stdout or output
        assert "Unknown output format" in (result.stdout + (result.output or ""))


def test_contacts_and_study_persons_share_one_person_sheet(tmp_path):
    """Two add_sheet('Person') calls must not yield 'Person' and 'Person1'.

    openpyxl silently renames a duplicate sheet title, so the shipped miappe
    examples — which carry both investigation contacts and study persons —
    exported two sheets, splitting the person records under a name nothing
    imports.
    """
    import typer
    from openpyxl import load_workbook

    app = typer.Typer()
    app.command()(export_example)

    out = tmp_path / "example.xlsx"
    result = runner.invoke(app, ["miappe/1.1", "-o", str(out)])
    assert result.exit_code == 0, result.output

    names = load_workbook(out).sheetnames
    assert "Person1" not in names
    assert names.count("Person") == 1
