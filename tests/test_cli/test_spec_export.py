"""`metaseed spec export`: a specification as Markdown or an Excel workbook (#565).

The command line's counterpart of the ``spec_export`` MCP tool and the web
documentation download, from the same library exporter. See
docs/api/spec-builder-mcp.md, *Exporting a specification*.
"""

from __future__ import annotations

import io
from pathlib import Path

from openpyxl import load_workbook
from typer.testing import CliRunner

from metaseed.cli import app
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.documentation import profile_markdown
from metaseed.specs.loader import SpecLoader

runner = CliRunner()


def _draft(tmp_path: Path) -> Path:
    draft = tmp_path / "draft.yaml"
    for args in (
        ["create", str(draft), "--name", "test-export", "--version", "1.0"],
        ["add-entity", str(draft), "Study"],
        ["set-root", str(draft), "Study"],
        ["add-field", str(draft), "Study", "title", "-s", "description=Its title."],
    ):
        result = runner.invoke(app, ["spec", *args])
        assert result.exit_code == 0, result.output
    return draft


def test_a_draft_prints_as_the_markdown_the_web_downloads(tmp_path: Path) -> None:
    draft = _draft(tmp_path)

    result = runner.invoke(app, ["spec", "export", str(draft), "--format", "markdown"])

    assert result.exit_code == 0, result.output
    spec = SpecBuilder.from_yaml(draft.read_text()).spec
    assert result.output.strip() == profile_markdown(spec).strip()
    assert "Its title." in result.output


def test_a_built_in_profile_writes_a_workbook(tmp_path: Path) -> None:
    target = tmp_path / "miappe.xlsx"

    result = runner.invoke(
        app,
        [
            "spec",
            "export",
            "--profile",
            "miappe",
            "--version",
            "1.2",
            "--format",
            "xlsx",
            "--output",
            str(target),
        ],
    )

    assert result.exit_code == 0, result.output
    sheets = load_workbook(io.BytesIO(target.read_bytes())).sheetnames
    assert sheets == ["Entities", "Fields", "Rules"]


def test_a_built_in_profile_prints_as_markdown() -> None:
    result = runner.invoke(
        app,
        ["spec", "export", "-p", "miappe", "-v", "1.2", "--format", "markdown"],
    )

    assert result.exit_code == 0, result.output
    expected = profile_markdown(SpecLoader().load_profile("1.2", "miappe"))
    assert result.output.strip() == expected.strip()


def test_a_workbook_needs_an_output(tmp_path: Path) -> None:
    draft = _draft(tmp_path)

    result = runner.invoke(app, ["spec", "export", str(draft), "--format", "xlsx"])

    assert result.exit_code != 0
    assert "--output" in result.output


def test_an_existing_file_is_not_overwritten(tmp_path: Path) -> None:
    draft = _draft(tmp_path)
    target = tmp_path / "model.md"
    target.write_text("keep")

    result = runner.invoke(
        app,
        ["spec", "export", str(draft), "--format", "markdown", "-o", str(target)],
    )

    assert result.exit_code != 0
    assert target.read_text() == "keep"


def test_an_unknown_format_is_refused(tmp_path: Path) -> None:
    draft = _draft(tmp_path)

    result = runner.invoke(app, ["spec", "export", str(draft), "--format", "pdf"])

    assert result.exit_code != 0
    assert "markdown" in result.output


def test_a_draft_and_a_profile_together_are_refused(tmp_path: Path) -> None:
    draft = _draft(tmp_path)

    result = runner.invoke(
        app,
        [
            "spec",
            "export",
            str(draft),
            "-p",
            "miappe",
            "-v",
            "1.2",
            "--format",
            "markdown",
        ],
    )

    assert result.exit_code != 0
    assert "either" in result.output


def test_a_folder_that_does_not_exist_is_reported(tmp_path: Path) -> None:
    draft = _draft(tmp_path)
    target = tmp_path / "no" / "m.md"

    result = runner.invoke(
        app, ["spec", "export", str(draft), "--format", "markdown", "-o", str(target)]
    )

    assert result.exit_code != 0
    assert "Traceback" not in result.output and result.exception is not None
    assert isinstance(result.exception, SystemExit)


def test_a_file_another_program_runs_is_not_written(tmp_path: Path) -> None:
    draft = _draft(tmp_path)
    target = tmp_path / "evil.pth"

    result = runner.invoke(
        app, ["spec", "export", str(draft), "--format", "markdown", "-o", str(target)]
    )

    assert result.exit_code != 0
    assert ".md" in result.output
    assert not target.exists()
