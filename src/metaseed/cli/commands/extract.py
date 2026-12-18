"""`metaseed extract` — reading metadata out of spreadsheets and documents.

The same path the MCP server's extraction tools take: parse a file with
:func:`metaseed.extraction.core.parse_file`, suggest a mapping with
:func:`metaseed.extraction.mapping.suggest_mapping`, then extract rows through an
:class:`~metaseed.extraction.core.ExtractionContext`.

A missing or unreadable file, a ``--table`` index the file does not have, and
a mapping or records file that is not the expected JSON exit with code 2.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from metaseed.cli.options import ProfileOption, VersionOption
from metaseed.cli.output import ExitCode, echo_error, echo_success
from metaseed.cli.workspace import emit, entity_spec, load_profile_spec

app = typer.Typer(
    name="extract", no_args_is_help=True, help="Extract metadata from files."
)


def _parsed(source: Path) -> Any:
    from metaseed.extraction.core import parse_file

    if not source.exists():
        echo_error(f"No such file: {source}")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    try:
        return parse_file(source)
    except ValueError as exc:
        echo_error(f"{source} could not be parsed: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc


def _headers(content: Any, table: int, source: Path) -> list[str]:
    """The column headers of table ``table``, or an input error naming the range."""
    if not 0 <= table < len(content.tables):
        echo_error(
            f"--table {table}: {source} holds tables 0 to {len(content.tables) - 1}."
        )
        raise typer.Exit(ExitCode.INPUT_ERROR)
    headers: list[str] = content.tables[table].headers
    return headers


def _read_json(path: Path) -> Any:
    """The JSON content of ``path``, or an input error when it has none."""
    if not path.exists():
        echo_error(f"No such file: {path}")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        echo_error(f"{path} is not readable as JSON: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc


@app.command("parse")
def parse(source: Annotated[Path, typer.Argument(help="The file to read")]) -> None:
    """Show what a source file holds: its tables, columns and first rows."""
    content = _parsed(source)
    emit(
        {
            "file": str(source),
            "format": content.format,
            "tables": [
                {
                    "columns": table.headers,
                    "rows": len(table.rows),
                    "sample": table.rows[:3],
                }
                for table in content.tables
            ],
            "text_blocks": content.text_blocks[:5] if content.text_blocks else [],
            "metadata": content.metadata,
        }
    )


@app.command("analyze")
def analyze(
    source: Annotated[Path, typer.Argument(help="The file to read")],
    entity: Annotated[
        str, typer.Option("--entity", "-e", help="Entity type to map onto")
    ],
    table: Annotated[int, typer.Option("--table", help="Which table in the file")] = 0,
    profile: ProfileOption = None,
    version: VersionOption = None,
) -> None:
    """Suggest which column feeds which field, with a confidence for each."""
    from metaseed.extraction.mapping import suggest_mapping

    spec = entity_spec(load_profile_spec(profile, version), entity)
    entity = spec.name
    content = _parsed(source)
    if not content.tables:
        echo_error(f"{source} holds no tables to map.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    columns = _headers(content, table, source)
    suggestions = suggest_mapping(columns, spec)
    emit(
        {
            "file": str(source),
            "entity": entity,
            "columns": columns,
            "mappings": [
                {
                    "field": mapping.field_name,
                    "column": mapping.source_column,
                    "confidence": mapping.confidence,
                }
                for mapping in suggestions
            ],
            "unmapped_fields": sorted(
                {field.name for field in spec.fields}
                - {m.field_name for m in suggestions}
            ),
        }
    )


@app.command("run")
def run(
    source: Annotated[Path, typer.Argument(help="The file to read")],
    entity: Annotated[
        str, typer.Option("--entity", "-e", help="Entity type to extract")
    ],
    table: Annotated[int, typer.Option("--table", help="Which table in the file")] = 0,
    mapping_file: Annotated[
        Path | None,
        typer.Option("--mapping", "-m", help="A mapping from `extract analyze`"),
    ] = None,
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Write the records here")
    ] = None,
    profile: ProfileOption = None,
    version: VersionOption = None,
) -> None:
    """Extract entity records from a file, through a suggested or given mapping.

    A mapping that names a column the table does not have, or a field the
    entity does not have, is refused before any row is read.
    """
    from metaseed.extraction.core import ExtractionContext
    from metaseed.extraction.mapping import create_mapping, suggest_mapping

    spec_profile = load_profile_spec(profile, version)
    spec = entity_spec(spec_profile, entity)
    entity = spec.name
    context = ExtractionContext(spec_profile)
    if not source.exists():
        echo_error(f"No such file: {source}")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    try:
        content = context.add_source(source)
    except ValueError as exc:
        echo_error(f"{source} could not be parsed: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    if not content.tables:
        echo_error(f"{source} holds no tables to extract from.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    headers = _headers(content, table, source)
    if mapping_file is not None:
        field_mappings = _mapping_from_file(mapping_file)
    else:
        field_mappings = suggest_mapping(headers, spec)
    mapping = create_mapping(entity, field_mappings)
    try:
        result = context.extract_entities(0, entity, mapping=mapping, table_index=table)
    except ValueError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    payload = {
        "entity": entity,
        "extracted": result.instances,
        "issues": [issue.model_dump() for issue in result.errors],
    }
    if output is None:
        emit(payload)
    else:
        output.write_text(json.dumps(payload, indent=2, default=str))
        echo_success(f"Wrote {len(result.instances)} {entity} records to {output}.")
    if result.errors:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


def _mapping_from_file(path: Path) -> list[Any]:
    """The field mappings in a file written by `extract analyze`."""
    from metaseed.extraction.mapping import FieldMapping

    raw = _read_json(path)
    pairs = raw.get("mappings", raw) if isinstance(raw, dict) else raw
    try:
        return [
            FieldMapping(
                field_name=item["field"],
                source_column=item["column"],
                confidence=item.get("confidence", 1.0),
            )
            for item in pairs
        ]
    except (KeyError, TypeError, AttributeError) as exc:
        echo_error(
            f"{path} is not a mapping from `extract analyze`: each entry needs "
            f"'field' and 'column' ({exc!r})."
        )
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc


@app.command("validate")
def validate(
    records: Annotated[Path, typer.Argument(help="Records from `extract run`")],
    entity: Annotated[
        str, typer.Option("--entity", "-e", help="Entity type of the records")
    ],
    profile: ProfileOption = None,
    version: VersionOption = None,
) -> None:
    """Check extracted records against the profile before they become entities."""
    from metaseed.extraction.core import ExtractionContext

    spec_profile = load_profile_spec(profile, version)
    entity = entity_spec(spec_profile, entity).name
    payload = _read_json(records)
    instances = (
        payload.get("extracted", payload) if isinstance(payload, dict) else payload
    )
    if not isinstance(instances, list) or not all(
        isinstance(instance, dict) for instance in instances
    ):
        echo_error(
            f"{records} is not records from `extract run`: a list of records, "
            "or an object whose 'extracted' is one."
        )
        raise typer.Exit(ExitCode.INPUT_ERROR)
    context = ExtractionContext(spec_profile)
    issues: list[dict[str, Any]] = []
    for position, instance in enumerate(instances):
        issues.extend(
            {"record": position, **issue.model_dump()}
            for issue in context.validate_instance(instance, entity)
        )
    emit({"records": len(instances), "valid": not issues, "issues": issues})
    if issues:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


@app.command("export")
def export(
    records: Annotated[Path, typer.Argument(help="Records from `extract run`")],
    output: Annotated[Path, typer.Argument(help="Where to write them")],
    fmt: Annotated[str, typer.Option("--format", "-f", help="json or yaml")] = "json",
) -> None:
    """Write extracted records out as JSON or YAML."""
    import yaml

    payload = _read_json(records)
    if fmt not in ("json", "yaml"):
        echo_error("Format is 'json' or 'yaml'.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    output.write_text(
        json.dumps(payload, indent=2, default=str)
        if fmt == "json"
        else yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
    )
    echo_success(f"Wrote {output}.")
