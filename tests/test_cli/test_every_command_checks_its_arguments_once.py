"""Every command checks its profile, version and entity type once, up front.

Review findings 14, 17 and 54: the same caller's mistake gave different exit
codes from different commands, and a few crashed with a traceback.

- An unknown entity type exited 1 (``validate`` on MIAPPE, reading as invalid
  data), 2 (``profile fields``), 3 (``template``, ``convert``) or 0
  (``extract validate`` on an empty records file, reporting it valid), and
  ``extract validate`` on records raised ``KeyError``.
- An unknown explicit version exited 1 from ``validate``.
- A records file that is a mapping, and a metadata file whose top level is a
  list, crashed ``extract validate`` and ``check`` with ``AttributeError``.

docs/api/cli.md: an unknown profile or version is ``3``; an entity type the
profile does not have is ``2`` and names the types it has.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import click
import pytest
import typer
from typer.testing import CliRunner

from metaseed.cli import app
from metaseed.cli.output import ExitCode

runner = CliRunner()
DATASET = "test-cli-argument-checks"

# Each command that names an entity type of a profile, with arguments that are
# valid except the entity type, which the test fills in.
ENTITY_COMMANDS: dict[str, Callable[[Path, str], list[str]]] = {
    "validate": lambda d, e: ["validate", str(d / "doc.yaml"), "-e", e],
    "template": lambda d, e: ["template", e],
    "convert": lambda d, e: [
        "convert",
        str(d / "doc.yaml"),
        str(d / "out.json"),
        "-e",
        e,
    ],
    "profile fields": lambda d, e: ["profile", "fields", e],
    "profile required": lambda d, e: ["profile", "required", e],
    "profile field": lambda d, e: ["profile", "field", e, "title"],
    "extract analyze": lambda d, e: ["extract", "analyze", str(d / "t.csv"), "-e", e],
    "extract run": lambda d, e: ["extract", "run", str(d / "t.csv"), "-e", e],
    "extract validate": lambda d, e: [
        "extract",
        "validate",
        str(d / "r.json"),
        "-e",
        e,
    ],
    "entity create": lambda d, e: ["entity", "create", DATASET, e],
    "entity list": lambda d, e: ["entity", "list", DATASET, "--type", e],
    "entity bulk-update": lambda d, e: [
        "entity",
        "bulk-update",
        DATASET,
        "--type",
        e,
        "--set",
        "title=x",
    ],
}

# Each command that looks a profile up by --profile and --version.
VERSION_COMMANDS: dict[str, Callable[[Path], list[str]]] = {
    "validate": lambda d: ["validate", str(d / "doc.yaml"), "-e", "Investigation"],
    "template": lambda d: ["template", "Investigation"],
    "convert": lambda d: [
        "convert",
        str(d / "doc.yaml"),
        str(d / "out.json"),
        "-e",
        "Investigation",
    ],
    "entities": lambda d: ["entities"],
    "check": lambda d: ["check", str(d / "doc.yaml")],
    "dataset create": lambda d: ["dataset", "create", "test-cli-unknown-version"],
    "dataset import": lambda d: [
        "dataset",
        "import",
        "test-cli-unknown-version",
        str(d / "entities.json"),
    ],
    "dataset import-record": lambda d: [
        "dataset",
        "import-record",
        "test-cli-unknown-version",
        "PRJEB1234",
    ],
    "profile schema": lambda d: ["profile", "schema"],
    "profile relationships": lambda d: ["profile", "relationships"],
    "profile fields": lambda d: ["profile", "fields", "Investigation"],
    "profile required": lambda d: ["profile", "required", "Investigation"],
    "profile field": lambda d: ["profile", "field", "Investigation", "title"],
    "profile linkml": lambda d: ["profile", "linkml"],
    "extract analyze": lambda d: [
        "extract",
        "analyze",
        str(d / "t.csv"),
        "-e",
        "Investigation",
    ],
    "extract run": lambda d: [
        "extract",
        "run",
        str(d / "t.csv"),
        "-e",
        "Investigation",
    ],
    "extract validate": lambda d: [
        "extract",
        "validate",
        str(d / "r.json"),
        "-e",
        "Investigation",
    ],
    "spec export": lambda d: ["spec", "export"],
}


@pytest.fixture
def files(tmp_path: Path) -> Path:
    (tmp_path / "doc.yaml").write_text("title: x\n")
    (tmp_path / "t.csv").write_text("title,description\nx,y\n")
    (tmp_path / "r.json").write_text('[{"title": "x"}]')
    (tmp_path / "entities.json").write_text("[]")
    result = runner.invoke(
        app, ["dataset", "create", DATASET, "--profile", "isa", "--version", "1.0"]
    )
    assert result.exit_code == 0, result.output
    return tmp_path


def _isa(argv: list[str], name: str, version: str = "1.0") -> list[str]:
    if name.startswith("entity "):
        return argv
    return [*argv, "--profile", "isa", "--version", version]


@pytest.mark.parametrize("name", sorted(ENTITY_COMMANDS))
def test_an_unknown_entity_type_is_an_input_error_naming_the_types(
    files: Path, name: str
) -> None:
    result = runner.invoke(app, _isa(ENTITY_COMMANDS[name](files, "Nosuch"), name))

    assert result.exception is None or isinstance(result.exception, SystemExit), (
        result.exception
    )
    assert result.exit_code == ExitCode.INPUT_ERROR, result.output
    assert "is not an entity" in result.output, result.output
    assert "Investigation" in result.output, result.output


@pytest.mark.parametrize("name", sorted(ENTITY_COMMANDS))
def test_an_entity_type_in_another_spelling_is_the_profiles(
    files: Path, name: str
) -> None:
    result = runner.invoke(
        app, _isa(ENTITY_COMMANDS[name](files, "investigation"), name)
    )

    assert "is not an entity" not in result.output, result.output


@pytest.mark.parametrize("name", sorted(VERSION_COMMANDS))
def test_an_unknown_version_is_a_configuration_error(files: Path, name: str) -> None:
    result = runner.invoke(app, _isa(VERSION_COMMANDS[name](files), name, "9.9"))

    assert result.exception is None or isinstance(result.exception, SystemExit), (
        result.exception
    )
    assert result.exit_code == ExitCode.CONFIG_ERROR, result.output
    assert "9.9" in result.output, result.output


def test_an_empty_records_file_with_an_unknown_entity_is_not_valid(
    files: Path,
) -> None:
    (files / "r.json").write_text("[]")

    result = runner.invoke(
        app, _isa(ENTITY_COMMANDS["extract validate"](files, "Nosuch"), "x")
    )

    assert result.exit_code == ExitCode.INPUT_ERROR, result.output


def test_a_records_file_that_is_not_a_list_of_records_is_an_input_error(
    files: Path,
) -> None:
    (files / "r.json").write_text('{"x": 1}')

    result = runner.invoke(
        app, _isa(ENTITY_COMMANDS["extract validate"](files, "Investigation"), "x")
    )

    assert result.exception is None or isinstance(result.exception, SystemExit), (
        result.exception
    )
    assert result.exit_code == ExitCode.INPUT_ERROR, result.output


def test_check_reports_a_file_that_is_not_a_mapping_and_checks_the_rest(
    tmp_path: Path,
) -> None:
    (tmp_path / "list.yaml").write_text("- a\n- b\n")
    (tmp_path / "doc.yaml").write_text("title: x\n")

    for target in (tmp_path / "list.yaml", tmp_path):
        result = runner.invoke(
            app, ["check", str(target), "--profile", "isa", "--version", "1.0"]
        )
        assert result.exception is None or isinstance(result.exception, SystemExit), (
            result.exception
        )
        assert result.exit_code == ExitCode.VALIDATION_ERROR, result.output
        assert "list.yaml" in result.output, result.output


def _core_commands() -> Iterator[tuple[str, click.Command]]:
    def walk(
        command: click.Command, path: list[str]
    ) -> Iterator[tuple[str, click.Command]]:
        if isinstance(command, click.Group) or hasattr(command, "list_commands"):
            context = click.Context(command)
            for name in command.list_commands(context):
                sub = command.get_command(context, name)
                if sub is not None:
                    yield from walk(sub, [*path, name])
        elif (command.callback.__module__ or "").startswith("metaseed.cli"):
            yield " ".join(path), command

    yield from walk(typer.main.get_command(app), [])


def test_the_tables_name_every_command_that_takes_these_arguments() -> None:
    """A command added with an entity type or a --version is checked too.

    ``spec`` commands name an entity of a draft, not of an installed profile;
    ``merge --version`` is the version of the profile it writes.
    """
    takes_entity, takes_version = set(), set()
    for name, command in _core_commands():
        options = {p.name: p for p in command.params}
        if name.startswith("spec ") and name != "spec export":
            continue
        if {"entity", "entity_type"} & set(options):
            takes_entity.add(name)
        if "version" in options and "--version" in options["version"].opts:
            takes_version.add(name)
    takes_version.discard("merge")

    assert takes_entity == set(ENTITY_COMMANDS)
    assert takes_version == set(VERSION_COMMANDS)
