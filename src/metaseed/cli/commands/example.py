"""CLI command for exporting example data."""

import json
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml

from metaseed.cli.output import ExitCode, echo_error, echo_success
from metaseed.examples import example_files as all_examples
from metaseed.specs.versioning import version_sort_key


def _list_examples(example_files: dict[str, Path]) -> None:
    typer.echo("Available example datasets:")
    typer.echo("")
    for name, path in sorted(example_files.items()):
        typer.echo(f"  {name:30} {path.name}")
    typer.echo("")
    typer.echo("Usage: metaseed example <profile/version> -o output.xlsx")
    typer.echo("       metaseed example miappe/1.1 -o example.xlsx")


def _example_key(profile: str, example_files: dict[str, Path]) -> str:
    """The ``<profile>/<version>`` key ``profile`` names; a bare profile is its latest.

    Raises:
        typer.Exit: If no example matches.
    """
    available = ", ".join(sorted(example_files))
    profile_input = profile.lower()
    if "/" in profile_input:
        example_key = profile_input
    else:
        matching = [k for k in example_files if k.startswith(f"{profile_input}/")]
        if not matching:
            echo_error(
                f"No examples for profile '{profile_input}'. Available: {available}"
            )
            raise typer.Exit(ExitCode.CONFIG_ERROR)
        # Numerically, so 1.10 beats 1.9. The keys are "<profile>/<version>".
        example_key = max(
            matching, key=lambda key: version_sort_key(key.split("/", 1)[-1])
        )
    if example_key not in example_files:
        echo_error(f"Example not found: '{example_key}'. Available: {available}")
        raise typer.Exit(ExitCode.CONFIG_ERROR)
    return example_key


def _example_workbook(example_key: str) -> bytes:
    """The example as the workbook the web interface's Export Excel writes (#665).

    Raises:
        typer.Exit: If the example cannot be read or its profile refuses it.
    """
    from metaseed.examples import ExampleError, read_example
    from metaseed.facade import ProfileFacade
    from metaseed.workbook.export import workbook_bytes

    profile, version = example_key.split("/", 1)
    try:
        example = read_example(profile, version)
    except ExampleError as e:
        echo_error(str(e))
        raise typer.Exit(ExitCode.INPUT_ERROR) from e
    facade = ProfileFacade(profile, version)
    facade.load_nested(example.document, example.root_entity)
    return workbook_bytes(facade)


def _example_as_yaml(data: dict[str, Any]) -> str:
    return str(
        yaml.dump(data, default_flow_style=False, sort_keys=False, allow_unicode=True)
    )


def _write_example(data: dict[str, Any], example_key: str, output: Path) -> None:
    """Write the example to ``output`` in the format its suffix names.

    Raises:
        typer.Exit: If the suffix names no format.
    """
    suffix = output.suffix.lower()
    if suffix in (".yaml", ".yml"):
        content: str | bytes = _example_as_yaml(data)
    elif suffix == ".json":
        content = json.dumps(data, indent=2, ensure_ascii=False)
    elif suffix == ".xlsx":
        content = _example_workbook(example_key)
    else:
        echo_error(f"Unknown output format: {suffix}. Use .xlsx, .yaml, or .json")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    output.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        output.write_bytes(content)
    else:
        output.write_text(content, encoding="utf-8")
    echo_success(f"Example exported to {output}")


def export_example(
    profile: Annotated[
        str | None,
        typer.Argument(help="Profile name (miappe, isa, darwin-core)"),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", "-o", help="Output file path (.xlsx or .yaml)"),
    ] = None,
    list_examples: Annotated[
        bool, typer.Option("--list", "-l", help="List available examples")
    ] = False,
) -> None:
    """Export example data for a profile.

    Examples are fully populated sample datasets demonstrating each profile's
    entity types and relationships.

    Usage:
        metaseed example --list              # List available examples
        metaseed example miappe -o out.xlsx  # Export MIAPPE example to Excel
        metaseed example isa -o out.yaml     # Export ISA example to YAML

    `.xlsx` writes the workbook the web interface's Export Excel writes, for
    every profile; its Import reads it back.
    """
    example_files = all_examples()
    if list_examples or profile is None:
        _list_examples(example_files)
        return

    example_key = _example_key(profile, example_files)
    example_file = example_files[example_key]
    try:
        data = yaml.safe_load(example_file.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        echo_error(f"Invalid YAML in example: {e}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from None

    if output is None:
        typer.echo(_example_as_yaml(data))
        return
    _write_example(data, example_key, output)
