"""A specification's documentation files are decided in one place (#791).

The web interface's download, the ``spec_export`` MCP tool and ``metaseed spec
export`` each chose the content, media type and file name of a format, and
they disagreed: the web offered a fields CSV the others refused, and the MCP
tool named a file without replacing ``/``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from metaseed.agent.mcp.tools.spec_builder import _export
from metaseed.cli.app import app
from metaseed.specs import documentation
from metaseed.specs.loader import SpecLoader
from metaseed.ui.routes.explore import documentation_download


def documentation_file(spec, format: str):
    """The library's file, looked up when called so each test fails on its own."""
    return documentation.documentation_file(spec, format)


SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"


@pytest.fixture
def spec():
    return SpecLoader().load_profile("1.2", "miappe")


def test_every_format_has_its_content_media_type_and_name(spec) -> None:
    assert set(documentation.DOCUMENTATION_FORMATS) == {"markdown", "xlsx", "csv"}
    csv = documentation_file(spec, "csv")

    assert csv.filename == "miappe-1.2.csv"
    assert csv.media_type == "text/csv"
    assert csv.content.decode().splitlines()[0].startswith("Entity,Field,Type")


def _held(content: bytes, format: str) -> object:
    """A file's content, a workbook's as the values of its sheets."""
    if format != "xlsx":
        return content
    import io

    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(content))
    return {
        sheet.title: [list(row) for row in sheet.iter_rows(values_only=True)]
        for sheet in book.worksheets
    }


@pytest.mark.parametrize("format", ["markdown", "xlsx", "csv"])
def test_the_web_download_is_the_library_file(spec, format: str) -> None:
    expected = documentation_file(spec, format)

    response = documentation_download(spec, format)

    # A workbook records when it was written, so two built a second apart
    # differ in bytes; what they hold is the question.
    assert _held(bytes(response.body), format) == _held(expected.content, format)
    assert response.media_type == expected.media_type
    assert f'filename="{expected.filename}"' in response.headers["content-disposition"]


def test_the_mcp_tool_returns_the_fields_csv_as_text(spec) -> None:
    assert (
        _export(spec, "csv", None) == documentation_file(spec, "csv").content.decode()
    )


def test_the_mcp_tool_names_a_workbook_as_the_library_does(spec) -> None:
    result = json.loads(_export(spec, "xlsx", None))

    assert result["filename"] == documentation_file(spec, "xlsx").filename
    assert result["media_type"] == documentation_file(spec, "xlsx").media_type


def test_the_cli_prints_the_fields_csv(spec) -> None:
    result = CliRunner().invoke(
        app,
        [
            "spec",
            "export",
            "--profile",
            "miappe",
            "--version",
            "1.2",
            "--format",
            "csv",
        ],
    )

    assert result.exit_code == 0, result.output
    expected = documentation_file(spec, "csv").content.decode()
    assert result.output.splitlines() == expected.splitlines()


def test_only_the_library_calls_the_format_builders() -> None:
    builders = ("profile_markdown(", "profile_workbook(", "profile_fields_csv(")
    callers = sorted(
        path.relative_to(SRC).as_posix()
        for path in SRC.rglob("*.py")
        if any(b in path.read_text(encoding="utf-8") for b in builders)
    )

    assert callers == ["specs/documentation.py"]
