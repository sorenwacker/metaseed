"""A mapping to a column or field that does not exist is refused (#807).

Read as an empty cell, a misspelt column dropped its field from every record
while the extraction reported a count and no errors.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from metaseed.extraction.core import ExtractionContext
from metaseed.extraction.mapping import ColumnMapping, FieldMapping

from .helpers import get_tool

TABLE = "Identifier,Title\nINV-1,First\nINV-2,Second\n"


@pytest.fixture
def table(tmp_path: Path) -> Path:
    path = tmp_path / "investigations.csv"
    path.write_text(TABLE)
    return path


def _extract(table: Path, *fields: FieldMapping):
    ctx = ExtractionContext.from_profile("miappe", "1.1")
    ctx.add_source(table)
    mapping = ColumnMapping(entity_name="Investigation", fields=list(fields))
    return ctx.extract_entities(0, "Investigation", mapping=mapping)


def test_a_column_the_table_lacks_is_refused(table: Path) -> None:
    with pytest.raises(ValueError, match=r"'Titel'.*Identifier, Title"):
        _extract(
            table,
            FieldMapping(field_name="unique_id", source_column="Identifier"),
            FieldMapping(field_name="title", source_column="Titel"),
        )


def test_a_field_the_entity_lacks_is_refused(table: Path) -> None:
    with pytest.raises(ValueError, match=r"'titel'.*Investigation"):
        _extract(
            table,
            FieldMapping(field_name="unique_id", source_column="Identifier"),
            FieldMapping(field_name="titel", source_column="Title"),
        )


def test_a_mapping_that_names_what_exists_extracts_every_field(table: Path) -> None:
    result = _extract(
        table,
        FieldMapping(field_name="unique_id", source_column="Identifier"),
        FieldMapping(field_name="title", source_column="Title"),
        FieldMapping(field_name="description", source_column=None),
    )
    assert result.instances == [
        {"unique_id": "INV-1", "title": "First"},
        {"unique_id": "INV-2", "title": "Second"},
    ]
    assert result.errors == []


def test_the_mcp_tool_returns_the_refusal_as_its_error(table: Path) -> None:
    from metaseed.agent.mcp import server as srv

    tool = get_tool(srv.create_server(), "extract_entities")
    mapping = {
        "mappings": [
            {"field": "unique_id", "column": "Identifier"},
            {"field": "title", "column": "Titel"},
        ]
    }
    data = json.loads(
        tool(
            file_path=str(table),
            profile="miappe",
            version="1.1",
            entity="Investigation",
            mapping=json.dumps(mapping),
        )
    )
    assert "instances" not in data
    assert "'Titel'" in data["error"]


def test_extract_run_exits_with_an_input_error(table: Path, tmp_path: Path) -> None:
    from metaseed.cli import app

    mapping = tmp_path / "mapping.json"
    mapping.write_text(
        json.dumps(
            {
                "mappings": [
                    {"field": "unique_id", "column": "Identifier"},
                    {"field": "title", "column": "Titel"},
                ]
            }
        )
    )
    result = CliRunner().invoke(
        app,
        [
            "extract",
            "run",
            str(table),
            "-e",
            "Investigation",
            "-m",
            str(mapping),
            "-p",
            "miappe",
            "-v",
            "1.1",
        ],
    )
    assert result.exit_code == 2, result.output
    assert "'Titel'" in result.output
