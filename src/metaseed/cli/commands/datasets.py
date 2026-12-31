"""`metaseed dataset` — the saved datasets on this machine.

Each command names the dataset it acts on; there is no session to load into.
The work is done by the same objects the web interface and the MCP tools use:
:class:`~metaseed.repositories.filesystem_dataset.FilesystemDatasetRepository`
for storage and :class:`~metaseed.api.client.MetaseedClient` for the entities.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from metaseed.cli.options import ProfileOption, VersionOption
from metaseed.cli.output import ExitCode, echo_error, echo_success, echo_warning
from metaseed.cli.workspace import (
    emit,
    load_data,
    open_dataset,
    repository,
)
from metaseed.repositories.dataset_repository import DatasetData
from metaseed.wording import count_of

app = typer.Typer(name="dataset", no_args_is_help=True, help="Saved datasets.")


@app.command("list")
def list_datasets() -> None:
    """List the saved datasets, newest first."""
    emit(
        [
            {
                "name": info.name,
                "profile": info.profile,
                "version": info.version,
                "entities": info.entity_count,
                "created": info.created,
                "modified": info.modified,
                "hub": info.hub,
            }
            for info in repository().list()
        ]
    )


@app.command("show")
def show_dataset(
    name: Annotated[str, typer.Argument(help="Dataset name")],
    tree: Annotated[bool, typer.Option("--tree", help="As a nested tree")] = False,
) -> None:
    """Print a dataset's entities."""
    client, data = open_dataset(name)
    emit(
        {
            "name": data.name,
            "profile": data.profile,
            "version": data.version,
            "created": data.created,
            "modified": data.modified,
            "hub": data.hub,
            **client.serialize(format="tree" if tree else "flat"),
        }
    )


@app.command("create")
def create_dataset(
    name: Annotated[str, typer.Argument(help="Dataset name")],
    profile: ProfileOption = None,
    version: VersionOption = None,
) -> None:
    """Create an empty dataset bound to a profile version."""
    from metaseed.cli.workspace import resolve_profile_version

    profile_name, profile_version = resolve_profile_version(profile, version)
    if repository().exists(name):
        echo_error(f"A dataset named '{name}' already exists.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    try:
        info = repository().save(
            name, DatasetData(name=name, profile=profile_name, version=profile_version)
        )
    except ValueError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    echo_success(f"Created '{info.name}' ({info.profile} {info.version}).")


@app.command("delete")
def delete_dataset(name: Annotated[str, typer.Argument(help="Dataset name")]) -> None:
    """Delete a saved dataset."""
    if not repository().delete(name):
        echo_error(f"No dataset named '{name}'.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    echo_success(f"Deleted '{name}'.")


@app.command("import")
def import_dataset(
    name: Annotated[
        str,
        typer.Argument(
            help="Name to save the dataset under, as `dataset list` shows it; "
            "a dataset of that name is replaced"
        ),
    ],
    source: Annotated[Path, typer.Argument(help="JSON or YAML file of entities")],
    profile: Annotated[
        str | None,
        typer.Option("--profile", "-p", help="Profile of a bare list of entities"),
    ] = None,
    version: Annotated[
        str | None,
        typer.Option(
            "--version", "-v", help="Profile version; the latest when omitted"
        ),
    ] = None,
) -> None:
    """Save the entities of a JSON or YAML file as a dataset.

    The file is a dataset saved earlier (with ``profile``, ``version`` and an
    ``entities`` list) or a bare list of entities, for which ``--profile`` names
    the profile. A profile given without a version takes its latest version.

    The file is loaded through the client and what loaded is stored, in the
    flat form ``serialize()`` writes. An Investigation with its Studies and
    Samples written inside it is stored as one entity each, and the count
    reported includes them.
    """
    import yaml

    if not source.exists():
        echo_error(f"No such file: {source}")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    try:
        payload: Any = yaml.safe_load(source.read_text())
    except yaml.YAMLError as exc:
        echo_error(f"{source} is not readable as JSON or YAML: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    entities = payload.get("entities") if isinstance(payload, dict) else payload
    if not isinstance(entities, list):
        echo_error(f"{source} holds no list of entities.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    stored = isinstance(payload, dict) and payload.get("profile")
    profile_name = profile or (payload.get("profile") if stored else None)
    profile_version = version or (payload.get("version") if stored else None)
    if not profile_name:
        echo_error("The file does not name a profile; pass --profile and --version.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    from metaseed.cli.workspace import resolve_profile_version

    # Checks the profile exists and fills a missing version with its latest,
    # as `create` does; an empty version saved here no command could open.
    profile_name, profile_version = resolve_profile_version(
        str(profile_name), str(profile_version) if profile_version else None
    )
    from metaseed.api.client import MetaseedClient

    # Stored as loaded, so the file holds the flat form every reader expects:
    # an Investigation saved with its Studies inside it was stored as written
    # and stayed one entity for every later command (#500).
    client = MetaseedClient(profile_name, profile_version)
    unplaced: list[str] = []
    relinked: list[str] = []
    try:
        client.load(
            {"entities": entities},
            on_skip=lambda skip: unplaced.append(
                f"{skip.entity_type or 'an entity'} ({skip.reason})"
            ),
            on_relink=lambda replaced: relinked.append(str(replaced)),
        )
    except ValueError as exc:
        echo_error(f"{source}: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    if unplaced:
        # Stored as loaded, so storing would drop them with nothing but a lower
        # count to show for it (#513).
        echo_error(
            f"{source} holds {count_of(len(unplaced), 'entity', 'entities')} {profile_name} "
            f"{profile_version} cannot place; nothing was written: "
            + "; ".join(sorted(set(unplaced))[:5])
        )
        raise typer.Exit(ExitCode.INPUT_ERROR)
    data = DatasetData(
        name=name,
        profile=profile_name,
        version=profile_version,
        entities=client.serialize()["entities"],
    )
    try:
        info = repository().save(name, data)
    except ValueError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    echo_success(
        f"Wrote {count_of(info.entity_count, 'entity', 'entities')} into '{name}'."
    )
    # Each parent link the file contradicted, set from the record holding it (#879).
    for line in relinked:
        typer.echo(line)
    # Saved as loaded, as the web interface's import does, and said.
    unresolved = client.unresolved_references()
    if unresolved:
        echo_warning(
            f"{count_of(len(unresolved), 'reference names', 'references name')} "
            "no record:"
        )
        for line in unresolved:
            typer.echo(line)


@app.command("import-record")
def import_record(
    name: Annotated[str, typer.Argument(help="Dataset name to write")],
    accession: Annotated[str, typer.Argument(help="Accession or URL of the record")],
    profile: ProfileOption = None,
    version: VersionOption = None,
) -> None:
    """Fetch a public record through an import adapter and save it.

    The adapter is chosen by profile, from the same registry the web interface
    and the MCP server use, so all three import the same way.

    The dataset takes the profile and version of the record the adapter
    returns. A profile no installed adapter imports into, and a record that
    holds no metadata, write nothing and exit with an error.
    """
    from metaseed.adapters import ImportSourceError, NoImporterError, fetch_record
    from metaseed.cli.workspace import resolve_profile_version
    from metaseed.settings import Settings

    profile_name, _version = resolve_profile_version(profile, version)
    try:
        client = fetch_record(
            profile_name, accession, enabled=Settings().adapter_enabled
        )
    except NoImporterError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.CONFIG_ERROR) from exc
    except ImportSourceError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    except Exception as exc:
        echo_error(f"Importing '{accession}' into {profile_name} failed: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    data = DatasetData(
        name=name,
        profile=client.profile,
        version=client.version,
        entities=client.serialize()["entities"],
    )
    try:
        info = repository().save(name, data)
    except ValueError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    echo_success(
        f"Imported {accession} into '{name}' ({count_of(info.entity_count, 'entity', 'entities')})."
    )


@app.command("validate")
def validate_dataset(name: Annotated[str, typer.Argument(help="Dataset name")]) -> None:
    """Validate every entity of a dataset against its profile."""
    from metaseed.settings import Settings

    client, _data = open_dataset(name)
    result = client.validate(enabled=Settings().adapter_enabled)
    emit(
        {
            "dataset": name,
            "valid": result.valid,
            "issues": [
                {
                    "entity_id": issue.entity_id,
                    "field": issue.field,
                    "message": issue.message,
                    "rule": issue.rule,
                    "kind": issue.kind,
                }
                for issue in result.issues
            ],
            # What could not be checked, such as a term while its source was
            # down: reported, and not a reason to fail.
            "not_checked": [
                {
                    "entity_id": warning.entity_id,
                    "field": warning.field,
                    "message": warning.message,
                    "rule": warning.rule,
                }
                for warning in result.warnings
            ],
        }
    )
    if not result.valid:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


@app.command("validate-links")
def validate_links(name: Annotated[str, typer.Argument(help="Dataset name")]) -> None:
    """Report a dataset's links: entities not placed, and links left unset.

    `unplaced` lists entities at the top of the dataset whose type the
    profile places under a parent; any of them fails the command. `warnings`
    lists links the profile makes possible and the dataset leaves unset (an
    empty list of references, an entity nothing refers to, a container with
    no child); they are advice. The MCP tool `validate_relationships` prints
    the same report.
    """
    client, _ = open_dataset(name)
    report = client.link_report()
    emit({"dataset": name, **report.to_dict()})
    if report.unplaced:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


@app.command("export")
def export_dataset(
    name: Annotated[str, typer.Argument(help="Dataset name")],
    fmt: Annotated[
        str,
        typer.Option(
            "--format",
            "-f",
            help="json, yaml, xlsx (the web interface's Excel workbook), or an adapter key",
        ),
    ] = "json",
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="File to write, or the directory for an export of several files; standard output when omitted",
        ),
    ] = None,
) -> None:
    """Write a dataset out as JSON, YAML, Excel, or through an export adapter.

    `xlsx` writes the workbook the web interface's Export Excel writes, which
    its Import reads back; it needs `--output`. `metaseed plugin list` shows
    which adapter formats are installed.
    """
    import yaml

    from metaseed.adapters import (
        EmptyExportError,
        actions_for_profile,
        find_action,
        run_export,
    )

    if fmt == "xlsx" and output is None:
        echo_error("An Excel workbook is written to a file: give --output.")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    client, data = open_dataset(name)
    files: dict[str, str | bytes]
    if fmt == "xlsx":
        from metaseed.workbook.export import workbook_bytes

        # open_dataset has refused a dataset the profile cannot place in full,
        # so the client holds every stored entity.
        files = {f"{name}.xlsx": workbook_bytes(client)}
    elif fmt in ("json", "yaml"):
        payload = {
            "profile": data.profile,
            "version": data.version,
            **client.serialize(),
        }
        text = (
            json.dumps(payload, indent=2, default=str)
            if fmt == "json"
            else yaml.safe_dump(payload, sort_keys=False, allow_unicode=True)
        )
        files = {f"{name}.{fmt}": text}
    else:
        action = find_action(fmt)
        from metaseed.settings import Settings

        offered = [
            a.key
            for a in actions_for_profile(
                data.profile, kind="export", enabled=Settings().adapter_enabled
            )
        ]
        if action is None or fmt not in offered:
            echo_error(
                f"'{fmt}' is not an export this profile offers. "
                f"Available: {', '.join(['json', 'yaml', 'xlsx', *sorted(offered)])}."
            )
            raise typer.Exit(ExitCode.INPUT_ERROR)
        try:
            files = run_export(
                action,
                client,
                catalog_metadata=data.catalog_metadata,
                identifier=name,
            )
        except EmptyExportError as exc:
            echo_error(str(exc))
            raise typer.Exit(ExitCode.INPUT_ERROR) from exc
        except Exception as exc:
            echo_error(f"{action.label} failed: {exc}")
            raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    if output is None:
        for content in files.values():
            typer.echo(content if isinstance(content, str) else content.decode())
        return
    directory = output if len(files) > 1 else output.parent
    directory.mkdir(parents=True, exist_ok=True)
    for filename, content in files.items():
        path = output if len(files) == 1 else directory / filename
        path.write_bytes(content.encode() if isinstance(content, str) else content)
    echo_success(f"Wrote {', '.join(sorted(files))} to {output}.")


@app.command("upgrade")
def upgrade(
    name: Annotated[str, typer.Argument(help="Dataset name")],
    to: Annotated[
        str | None,
        typer.Option("--to", help="The version to upgrade to; the newest if omitted"),
    ] = None,
    apply: Annotated[
        bool, typer.Option("--apply", help="Write the upgrade (default: report only)")
    ] = False,
) -> None:
    """Move a dataset to a newer version of its profile, in place.

    Reports the values the upgrade drops, because the newer version has no
    field for them, and how many records will not pass its checks; writes the
    upgrade only with ``--apply``. Records the newer version has no place for
    refuse it (docs/guides/spec-builder.md).
    """
    from metaseed.settings import Settings
    from metaseed.upgrade import newer_versions, plan_upgrade, upgrade_dataset

    data = load_data(name)
    if to is None:
        newer = newer_versions(data.profile, data.version)
        if not newer:
            typer.echo(
                f"'{name}' is on the newest installed version of {data.profile} "
                f"({data.version})."
            )
            return
        to = newer[-1]
    try:
        plan = plan_upgrade(data, to, enabled=Settings().adapter_enabled)
    except ValueError as exc:
        echo_error(str(exc))
        raise typer.Exit(ExitCode.INPUT_ERROR) from None
    if plan.blocking:
        echo_error(f"Upgrading '{name}' to {to} would lose whole records:")
        for line in plan.blocking:
            echo_error(f"  {line}")
        raise typer.Exit(ExitCode.INPUT_ERROR)
    typer.echo(f"Upgrading '{name}' from {data.profile} {data.version} to {to}:")
    for dropped in plan.dropped:
        typer.echo(
            f"  {dropped.entity_type}.{dropped.field}: "
            f"{count_of(dropped.count, 'value')} dropped"
        )
    if plan.failing_records:
        typer.echo(
            f"  {count_of(plan.failing_records, 'record')} will not pass the "
            f"checks of {to}; `metaseed dataset validate {name}` names them."
        )
    if not plan.dropped and not plan.failing_records:
        typer.echo("  every value has a field, and every record passes its checks.")
    if not apply:
        typer.echo("Nothing written. Run again with --apply to upgrade.")
        return
    repository().save(name, upgrade_dataset(data, plan))
    echo_success(f"Saved '{name}' on {data.profile} {to}.")


@app.command("info")
def dataset_info(name: Annotated[str, typer.Argument(help="Dataset name")]) -> None:
    """Profile, version and entity counts of a dataset."""
    data = load_data(name)
    counts: dict[str, int] = {}
    for entity in data.entities:
        entity_type = str(entity.get("_type", "?"))
        counts[entity_type] = counts.get(entity_type, 0) + 1
    emit(
        {
            "name": data.name,
            "profile": data.profile,
            "version": data.version,
            "entities": len(data.entities),
            "by_type": dict(sorted(counts.items())),
            "hub": data.hub,
        }
    )
