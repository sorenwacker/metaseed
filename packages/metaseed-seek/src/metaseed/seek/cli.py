"""`metaseed seek` — provisioning a FAIRDOM-SEEK instance and pushing to it.

Wrappers over :mod:`metaseed.seek`, the same functions the SEEK page calls, so
a sync from a terminal creates exactly what a sync from the browser creates.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml

from metaseed.cli.plugin_host import (
    ExitCode,
    ProfileOption,
    VersionOption,
    echo_error,
    echo_success,
    emit,
    load_profile_spec,
    open_dataset,
)
from metaseed.settings import Settings
from metaseed.wording import count_of

app = typer.Typer(name="seek", no_args_is_help=True, help="FAIRDOM-SEEK.")


def _client() -> Any:
    """The configured SEEK client, or exit saying what is missing."""
    from metaseed.seek import client_from_settings

    try:
        return client_from_settings(Settings().get_adapter_config("seek"))
    except ValueError as exc:
        echo_error(
            f"{exc} (`metaseed plugin config seek --set url=... --set api_key=...`)"
        )
        raise typer.Exit(ExitCode.CONFIG_ERROR) from exc


@app.command("check")
def check() -> None:
    """Say whether the stored URL and key reach a SEEK instance."""
    from metaseed.seek.connection import check_connection

    outcome = check_connection(Settings().get_adapter_config("seek"))
    typer.echo(outcome.message)
    for identifier, title in outcome.projects:
        typer.echo(f"  {identifier}  {title}")
    if not outcome.ok:
        raise typer.Exit(ExitCode.CONFIG_ERROR)


@app.command("preview")
def preview(
    profile: ProfileOption = None,
    version: VersionOption = None,
) -> None:
    """Show the SEEK model a profile would create, without touching an instance."""
    from metaseed.seek.preview import build_model_preview

    spec = load_profile_spec(profile, version)
    model = build_model_preview(spec)
    emit(
        {
            "profile": spec.name,
            "version": spec.version,
            "sample_types": [
                {
                    "title": sample_type.title,
                    "template": getattr(sample_type, "template", None),
                    "level": getattr(sample_type, "level", None),
                    "attributes": [a.name for a in sample_type.attributes],
                }
                for sample_type in model.sample_types
            ],
        }
    )


@app.command("provision")
def provision(
    profile: ProfileOption = None,
    version: VersionOption = None,
    project_id: Annotated[
        str | None, typer.Option("--project", help="SEEK project id")
    ] = None,
) -> None:
    """Create the Sample Types and controlled vocabularies a profile needs."""
    from metaseed.seek.client import target_project_id
    from metaseed.seek.provision import provision_profile
    from metaseed.services.terms import get_term_source

    spec = load_profile_spec(profile, version)
    client = _client()
    target = target_project_id(
        client,
        requested=project_id,
        configured=Settings().get_adapter_config("seek").get("project_id"),
    )
    try:
        result = provision_profile(
            client, spec, project_id=target, term_source=get_term_source()
        )
    except Exception as exc:
        echo_error(f"Provisioning failed: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    emit(
        {
            "project": target,
            "vocabularies": result.cv_ids,
            "sample_types": result.sample_type_ids,
            "created": result.created,
            "reused": result.reused,
            "errors": result.errors,
        }
    )
    if result.errors:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


@app.command("sync")
def sync(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    project_id: Annotated[
        str | None, typer.Option("--project", help="SEEK project id")
    ] = None,
) -> None:
    """Push a dataset into SEEK as Investigations, Studies, Assays and Samples."""
    from metaseed.seek.client import target_project_id
    from metaseed.seek.provision import resolve_cv_ids
    from metaseed.seek.sync import sync_dataset_to_seek

    metaseed_client, data = open_dataset(dataset)
    client = _client()
    target = target_project_id(
        client,
        requested=project_id,
        configured=Settings().get_adapter_config("seek").get("project_id"),
    )
    profile = load_profile_spec(data.profile, data.version)
    try:
        result = sync_dataset_to_seek(
            client,
            metaseed_client,
            project_id=target,
            cv_ids=resolve_cv_ids(client, profile),
        )
    except Exception as exc:
        echo_error(f"Sync failed: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    emit(
        {
            "project": target,
            "investigations": result.investigations,
            "studies": result.studies,
            "assays": result.assays,
            "samples": len(result.samples),
            "data_files": len(result.data_files),
            "reused": len(result.reused),
            "skipped": result.skipped,
            "unlinked": result.unlinked,
            "notes": result.notes,
            "errors": result.errors,
            "refused": result.refused,
        }
    )
    if result.errors:
        raise typer.Exit(ExitCode.VALIDATION_ERROR)


@app.command("isa-rdf")
def isa_rdf(
    dataset: Annotated[str, typer.Argument(help="Dataset name")],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output", "-o", help="File to write; standard output when omitted"
        ),
    ] = None,
) -> None:
    """Write a dataset as FAIR Data Station ISA RDF."""
    from metaseed.seek.fairds import to_fair_data_station_rdf

    client, _data = open_dataset(dataset)
    text = to_fair_data_station_rdf(client)
    if output is None:
        typer.echo(text)
        return
    output.write_text(text)
    echo_success(f"Wrote {output}.")


@app.command("isa-templates")
def isa_templates(
    profile: ProfileOption = None,
    version: VersionOption = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output", "-o", help="File to write; standard output when omitted"
        ),
    ] = None,
) -> None:
    """Write a profile as SEEK ISA Template JSON, ready to populate an instance.

    Refused, writing nothing, when the templates break a SEEK rule: SEEK would
    reject them on upload with a message that names no field. Also refused when
    two columns of one name list different terms, since SEEK would give both
    the vocabulary titled like the column.
    """
    from metaseed.seek.template_rules import template_problems, vocabulary_clashes
    from metaseed.seek.templates import to_isa_template_json

    spec = load_profile_spec(profile, version)
    problems = [*template_problems(spec), *vocabulary_clashes(spec)]
    if problems:
        echo_error(
            f"{count_of(len(problems), 'SEEK rule')} broken; no templates written:\n"
            + "\n".join(f"  {problem}" for problem in problems)
        )
        raise typer.Exit(ExitCode.VALIDATION_ERROR)
    payload = to_isa_template_json(spec)
    text = json.dumps(payload, indent=2)
    if output is None:
        typer.echo(text)
        return
    output.write_text(text)
    echo_success(f"Wrote {output}.")


@app.command("extended-metadata")
def extended_metadata(
    profile: ProfileOption = None,
    version: VersionOption = None,
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help="Directory to write the type files into"),
    ] = Path(),
) -> None:
    """Write the profile's Extended Metadata Type files for the connected SEEK.

    One file per type that is ready to upload, carrying the instance's ids for
    its vocabularies and nested types; the others are listed as installed or
    waiting. An administrator uploads the files under Server administration ->
    Extended Metadata Types -> New, nested types first, then runs this again.
    """
    from metaseed.seek.model_export import (
        ModelExportError,
        entities_without_type,
        read_instance,
        type_definitions,
        type_states,
    )

    spec = load_profile_spec(profile, version)
    try:
        definitions = type_definitions(spec)
    except ModelExportError as exc:
        echo_error(f"No Extended Metadata Types written: {exc}")
        raise typer.Exit(ExitCode.VALIDATION_ERROR) from exc
    states = type_states(definitions, read_instance(_client(), definitions))
    output.mkdir(parents=True, exist_ok=True)
    for state in states:
        title = state.definition.title
        if state.state == "ready" and state.document is not None:
            target = output / state.definition.filename
            target.write_text(json.dumps(state.document, indent=2) + "\n")
            typer.echo(f"ready      {title}: wrote {target}")
        elif state.state == "installed":
            typer.echo(f"installed  {title} (id {state.type_id})")
        else:
            typer.echo(f"waiting    {title}: needs " + ", ".join(state.waiting_for))
    missing = entities_without_type(spec)
    if missing:
        typer.echo(
            "No Extended Metadata Type named (seek.extended_metadata), so their "
            "fields reach SEEK only in the ISA-JSON export: " + ", ".join(missing)
        )


@app.command("model-ttl")
def model_ttl(
    profile: ProfileOption = None,
    version: VersionOption = None,
    output: Annotated[
        Path | None,
        typer.Option(
            "--output", "-o", help="File to write; standard output when omitted"
        ),
    ] = None,
) -> None:
    """Write a profile as the FAIR Data Station model, in Turtle."""
    from metaseed.seek.fairds import to_fair_data_station_model_rdf

    text = to_fair_data_station_model_rdf(load_profile_spec(profile, version))
    if output is None:
        typer.echo(text)
        return
    output.write_text(text)
    echo_success(f"Wrote {output}.")


@app.command(name="import-templates")
def seek_import_templates(
    profile: Annotated[Path, typer.Argument(help="Profile YAML to update")],
    templates: Annotated[
        list[Path], typer.Argument(help="SEEK ISA Template JSON files")
    ],
    write: Annotated[
        bool, typer.Option("--write", help="Rewrite the profile (default: report)")
    ] = False,
) -> None:
    """Re-derive a profile's template-bound entities from SEEK template files.

    Every entity whose ``seek.template`` names one of the templates gets that
    template's attributes as its fields, column for column: attribute type,
    required flag, title attribute, ISA tag and vocabulary. What only the
    profile knows (an Input field's reference, ontology terms, identity
    markers) is kept. The file is the source of truth SEEK's API does not
    expose once a template is installed.
    """
    import json

    from metaseed.seek.definitions import apply_isa_templates
    from metaseed.specs.spec_yaml import load_spec_yaml

    try:
        document = load_spec_yaml(profile.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        echo_error(f"{profile} is not a readable profile: {exc}")
        raise typer.Exit(ExitCode.INPUT_ERROR) from exc
    entries: list[dict[str, Any]] = []
    for path in templates:
        entries.extend(json.loads(path.read_text(encoding="utf-8"))["data"])
    applied = apply_isa_templates(document, entries)
    if not applied:
        echo_error("no entity of the profile names one of these templates")
        raise typer.Exit(ExitCode.VALIDATION_ERROR)
    for entity_name, dropped in applied.items():
        note = f" (dropped: {', '.join(dropped)})" if dropped else ""
        typer.echo(f"{entity_name}: re-derived from its template{note}")
    if write:
        profile.write_text(
            yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=120),
            encoding="utf-8",
        )
        echo_success(f"wrote {profile}")
    else:
        typer.echo("DRY RUN - use --write to rewrite the profile")
