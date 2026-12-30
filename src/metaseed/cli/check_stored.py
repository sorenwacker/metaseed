"""``metaseed check`` on a dataset file the dataset manager stored.

A stored file records its profile, version and entities; checking it as one
record of the default profile reported its own keys as unknown fields and never
looked at the entities (#548).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import typer

from metaseed.cli.output import echo_success, echo_warning
from metaseed.wording import count_of

if TYPE_CHECKING:
    from metaseed.api.schema import ValidationIssue

_STORED_KEYS = ("profile", "version", "entities")


def read_stored_dataset(path: Path) -> dict[str, Any] | None:
    """The file's content if it is a stored dataset, else ``None``."""
    if path.suffix != ".json":
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and all(k in data for k in _STORED_KEYS):
        return data
    return None


def check_stored_dataset(
    data: dict[str, Any],
    *,
    profile: str | None,
    version: str | None,
    quiet: bool,
) -> bool:
    """Validate every entity of a stored dataset; print the issues.

    Args:
        data: The stored file's content.
        profile: A profile to check against instead of the file's.
        version: A version to check against instead of the file's.
        quiet: Print nothing when the dataset is valid.

    Returns:
        Whether every entity could be placed and is valid.
    """
    from metaseed.cli.workspace import client_for

    profile = profile or str(data["profile"])
    version = version or str(data["version"])
    client = client_for(profile, version, f"Dataset {data.get('name', '')!r}")
    unplaced: list[str] = []
    client.load(
        {"entities": data["entities"]},
        on_skip=lambda skip: unplaced.append(
            f"{skip.entity_type or 'an entity'}: {skip.reason}"
        ),
    )
    from metaseed.settings import Settings

    result = client.validate(enabled=Settings().adapter_enabled)
    # Validation sees only what loaded; an entity the profile cannot place is
    # an error of the file, or the check passed a file it never fully read.
    valid = result.valid and not unplaced
    if valid and quiet:
        return True
    name = data.get("name", "")
    typer.echo(f"Dataset {name!r} checked against {profile} {version}")
    for entry in unplaced:
        typer.secho(f"  cannot be placed: {entry}", fg=typer.colors.RED)

    def where(issue: ValidationIssue) -> str:
        if not issue.entity_id:
            return issue.field
        entity = client.get_entity(issue.entity_id)
        return f"{entity.entity_type} {issue.entity_id}: {issue.field}"

    # As check prints them: what could not be checked does not fail the run.
    for warning in result.warnings:
        echo_warning(f"{where(warning)}: {warning.message}")
    for issue in result.issues:
        typer.secho(f"  {where(issue)}: {issue.message}", fg=typer.colors.RED)
    if valid:
        echo_success("Validation passed.")
    else:
        typer.secho(
            f"Validation failed: {count_of(len(result.issues) + len(unplaced), 'error')}",
            fg=typer.colors.RED,
        )
    return valid
