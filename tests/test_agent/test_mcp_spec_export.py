"""The ``spec_export`` MCP tool: a specification as Markdown or an Excel workbook (#565).

It writes the documentation the web spec builder and profile explorer download,
from the same library exporter, so an agent can hand a user the readable model.
See docs/api/spec-builder-mcp.md, *Exporting a specification*.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from metaseed.agent.mcp.server import create_server, reset_mcp_state
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.documentation import (
    documentation_file,
    profile_markdown,
    profile_workbook,
)
from metaseed.specs.loader import SpecLoader
from tests.test_agent.helpers import get_tool


@pytest.fixture
def server():
    """Fresh MCP server with a clean session draft per test."""
    reset_mcp_state()
    srv = create_server("test-spec-export")
    yield srv
    reset_mcp_state()


def run(server, tool: str, **kwargs) -> str:
    """Invoke a registered tool as an MCP client would and return its text."""
    fn = get_tool(server, tool)
    assert fn is not None, f"{tool} not registered"
    return asyncio.run(fn(**kwargs))


def export(server, **kwargs) -> str:
    return run(server, "spec_export", **kwargs)


DRAFT = "test-export"


def _draft(server) -> None:
    run(server, "spec_create", name=DRAFT, version="0.1")
    run(server, "spec_add_entity", draft=DRAFT, entity="Study", description="A study.")
    run(server, "spec_set_root_entity", draft=DRAFT, entity="Study")
    run(
        server,
        "spec_add_field",
        draft=DRAFT,
        entity="Study",
        field="title",
        field_type="string",
        description="Its title.",
    )


def _sheets(content: bytes) -> list[str]:
    return load_workbook(io.BytesIO(content)).sheetnames


def test_the_draft_exports_as_the_markdown_the_web_downloads(server) -> None:
    _draft(server)

    text = export(server, format="markdown", draft=DRAFT)

    assert "Study" in text and "title" in text and "Its title." in text
    draft = SpecBuilder.from_yaml(run(server, "spec_preview_yaml", draft=DRAFT)).spec
    assert text == profile_markdown(draft)


def test_a_built_in_profile_exports_as_markdown(server) -> None:
    text = export(server, format="markdown", profile="miappe", version="1.2")

    assert text == profile_markdown(SpecLoader().load_profile("1.2", "miappe"))


def test_the_workbook_comes_back_as_base64_with_a_file_name(server) -> None:
    result = json.loads(export(server, format="xlsx", profile="miappe", version="1.2"))

    assert result["filename"] == "miappe-1.2.xlsx"
    assert result["encoding"] == "base64"
    assert result["media_type"].endswith("spreadsheetml.sheet")
    content = base64.b64decode(result["content"])
    assert _sheets(content) == ["Entities", "Fields", "Rules"]
    assert _sheets(content) == _sheets(
        profile_workbook(SpecLoader().load_profile("1.2", "miappe"))
    )


def test_an_output_path_receives_the_file(server, tmp_path: Path) -> None:
    _draft(server)
    target = tmp_path / "model.xlsx"

    result = json.loads(
        export(server, format="xlsx", draft=DRAFT, output_path=str(target))
    )

    assert result == {
        "path": str(target),
        "format": "xlsx",
        "bytes": target.stat().st_size,
    }
    assert _sheets(target.read_bytes()) == ["Entities", "Fields", "Rules"]


def test_an_existing_file_is_not_overwritten(server, tmp_path: Path) -> None:
    _draft(server)
    target = tmp_path / "model.md"
    target.write_text("keep")

    result = json.loads(
        export(server, format="markdown", draft=DRAFT, output_path=str(target))
    )

    assert "error" in result
    assert target.read_text() == "keep"


def test_without_a_draft_or_profile_it_says_what_to_do(server) -> None:
    result = json.loads(export(server, format="markdown"))

    assert "error" in result and "draft" in result["error"]


def test_an_unknown_format_is_refused(server) -> None:
    _draft(server)

    result = json.loads(export(server, format="pdf", draft=DRAFT))

    assert "error" in result and "markdown" in result["error"]


def test_an_unknown_profile_is_refused(server) -> None:
    result = json.loads(export(server, format="markdown", profile="nope", version="9"))

    assert "error" in result


def test_a_profile_without_a_version_is_refused(server) -> None:
    result = json.loads(export(server, format="markdown", profile="miappe"))

    assert "error" in result and "version" in result["error"]


def test_the_web_routes_use_the_library_exporter() -> None:
    # One exporter: the web pages must not keep a copy that drifts from the MCP's.
    from metaseed.ui.routes import explore
    from metaseed.web import downloads

    assert downloads.documentation_file is documentation_file
    assert explore.documentation_download is downloads.documentation_download


def test_a_folder_that_does_not_exist_is_reported(server, tmp_path: Path) -> None:
    _draft(server)

    result = json.loads(
        export(
            server,
            format="markdown",
            draft=DRAFT,
            output_path=str(tmp_path / "no" / "m.md"),
        )
    )

    assert "error" in result and "no" in result["error"]


def test_a_file_another_program_runs_is_not_written(server, tmp_path: Path) -> None:
    # The content holds the draft's own text; a .pth file's import lines run at
    # every Python start (#572).
    _draft(server)
    target = tmp_path / "evil.pth"

    result = json.loads(
        export(server, format="markdown", draft=DRAFT, output_path=str(target))
    )

    assert "error" in result and ".md" in result["error"]
    assert not target.exists()


def test_a_workbook_needs_the_xlsx_suffix(server, tmp_path: Path) -> None:
    _draft(server)
    target = tmp_path / "model.md"

    result = json.loads(
        export(server, format="xlsx", draft=DRAFT, output_path=str(target))
    )

    assert "error" in result and ".xlsx" in result["error"]
    assert not target.exists()
