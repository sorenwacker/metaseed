"""``metaseed check`` on a dataset file the dataset manager stored.

A stored file records its profile, version and entities; checking it as one
record of the default profile reported its own keys as unknown fields and never
looked at the entities (#548).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer

from metaseed.cli.output import echo_success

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
        Whether every entity is valid.
    """
    from metaseed import MetaseedClient

    profile = profile or str(data["profile"])
    version = version or str(data["version"])
    client = MetaseedClient(profile, version)
    client.load({"entities": data["entities"]})
    result = client.validate()
    if result.valid and quiet:
        return True
    name = data.get("name", "")
    typer.echo(f"Dataset {name!r} checked against {profile} {version}")
    for issue in result.issues:
        where = issue.field
        if issue.entity_id:
            entity = client.get_entity(issue.entity_id)
            where = f"{entity.entity_type} {issue.entity_id}: {issue.field}"
        typer.secho(f"  {where}: {issue.message}", fg=typer.colors.RED)
    if result.valid:
        echo_success("Validation passed.")
    else:
        typer.secho(
            f"Validation failed: {len(result.issues)} error(s)", fg=typer.colors.RED
        )
    return result.valid
