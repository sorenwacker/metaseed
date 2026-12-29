"""Opening a saved dataset from the command line, and writing it back.

The MCP server and the web interface both act on one session's in-memory
dataset; a command line has no session, so every command names the dataset it
acts on. :func:`open_dataset` loads it into a :class:`MetaseedClient` — the
same object the routes and the tools work through — and :func:`save_dataset`
writes the result back under the same name, keeping the fields the repository
records (creation time, catalogue card, hub provenance) intact.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import typer

from metaseed.cli.output import ExitCode, echo_error
from metaseed.repositories.dataset_repository import DatasetData
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.wording import count_of

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient
    from metaseed.specs.schema import EntitySpec, ProfileSpec


def resolve_profile_version(
    profile: str | None, version: str | None
) -> tuple[str, str]:
    """The profile and version a command names, checked before it reads data.

    ``None`` takes the default profile and its latest version. Every command
    resolves them here, so an unknown profile or version, named or defaulted,
    is one message and exit code 3 everywhere (docs/api/cli.md, #760).

    Raises:
        typer.Exit: When the profile is unknown, or the version is not one it
            has or does not load (exit code 3).
    """
    from metaseed.profiles import ProfileFactory
    from metaseed.specs.loader import (
        ProfileMissingError,
        SpecLoader,
        SpecLoadError,
        not_found_message,
    )

    factory = ProfileFactory()
    name = profile or factory.get_default_profile()
    if name not in factory.list_profiles():
        echo_error(not_found_message(f"Unknown profile '{name}'", name))
        raise typer.Exit(ExitCode.CONFIG_ERROR)
    resolved = version or factory.get_latest_version(name)
    if resolved is None:
        echo_error(f"No versions found for profile '{name}'")
        raise typer.Exit(ExitCode.CONFIG_ERROR)
    try:
        SpecLoader().load_profile(version=resolved, profile=name)
    except ProfileMissingError as exc:
        installed = ", ".join(factory.list_versions(name))
        echo_error(f"Profile '{name}' has no version {resolved}; it has {installed}.")
        raise typer.Exit(ExitCode.CONFIG_ERROR) from exc
    except SpecLoadError as exc:
        echo_error(f"Could not load profile {name} {resolved}: {exc}")
        raise typer.Exit(ExitCode.CONFIG_ERROR) from exc
    return name, resolved


def load_profile_spec(profile: str | None, version: str | None) -> ProfileSpec:
    """A profile's spec, or exit with a config error naming it.

    Resolved by :func:`resolve_profile_version`, so a profile that cannot be
    loaded is one message and exit code 3 everywhere, never a traceback.
    """
    from metaseed.specs.loader import SpecLoader

    name, resolved = resolve_profile_version(profile, version)
    return SpecLoader().load_profile(version=resolved, profile=name)


def entity_spec(profile: ProfileSpec, entity: str) -> EntitySpec:
    """The profile's entity type a command names, or exit naming the types it has.

    Matched as the profile matches entity names (``investigation`` names
    ``Investigation``); every command that takes an entity type resolves it
    here, before it reads data, so an unknown one is exit code 2 everywhere.

    Raises:
        typer.Exit: When the profile has no such entity type (exit code 2).
    """
    try:
        return profile.get_entity(entity)
    except KeyError:
        echo_error(
            f"'{entity}' is not an entity of {profile.name} {profile.version}. "
            f"Available: {', '.join(sorted(profile.entities))}."
        )
        raise typer.Exit(ExitCode.INPUT_ERROR) from None


def repository() -> FilesystemDatasetRepository:
    """The saved-dataset store this machine uses."""
    return FilesystemDatasetRepository()


def load_data(name: str) -> DatasetData:
    """One saved dataset, or exit with a message naming it.

    Args:
        name: The dataset's name.

    Raises:
        typer.Exit: With :data:`ExitCode.INPUT_ERROR` when there is no such
            dataset.
    """
    try:
        return repository().load(name)
    except FileNotFoundError:
        echo_error(
            f"No dataset named '{name}'. `metaseed dataset list` shows what is saved."
        )
        raise typer.Exit(ExitCode.INPUT_ERROR) from None


def client_for(profile: str, version: str, holder: str) -> MetaseedClient:
    """A client for the profile a dataset names, or exit saying it cannot load.

    The one place a command turns a profile that is missing or unreadable into
    a message and exit code 3; ``check`` on a stored file ended in a traceback
    instead (#835).

    Args:
        profile: The profile's name.
        version: The profile's version.
        holder: What names the profile, for the message (``Dataset 'x'``).

    Raises:
        typer.Exit: When the profile cannot be loaded.
    """
    from metaseed.api.client import MetaseedClient
    from metaseed.api.errors import InvalidSpecError, ProfileNotFoundError

    try:
        return MetaseedClient(profile, version)
    except (ProfileNotFoundError, InvalidSpecError) as exc:
        echo_error(
            f"{holder} names profile {profile} {version}, which could not be "
            f"loaded: {exc}"
        )
        raise typer.Exit(ExitCode.CONFIG_ERROR) from exc


def open_dataset(name: str) -> tuple[MetaseedClient, DatasetData]:
    """A saved dataset as a loaded client, with the record it came from.

    Args:
        name: The dataset's name.

    Returns:
        The client holding its entities, and the stored record.

    Raises:
        typer.Exit: When the dataset or its profile cannot be loaded.
    """
    data = load_data(name)
    client = client_for(data.profile, data.version, f"Dataset '{name}'")
    if data.entities:
        # A node the profile cannot place is dropped by the load. Saving
        # serializes what loaded, so going on would write the truncation back
        # over the file -- the command refuses instead, naming what it could
        # not place.
        skipped: list[str] = []
        client.load(
            {"entities": data.entities},
            on_skip=lambda node: skipped.append(f"{node.entity_type} ({node.reason})"),
        )
        if skipped:
            echo_error(
                f"'{name}' holds {count_of(len(skipped), 'entity', 'entities')} profile {data.profile} "
                f"{data.version} cannot place, and changing it would lose them: "
                + "; ".join(sorted(set(skipped))[:5])
            )
            raise typer.Exit(ExitCode.CONFIG_ERROR)
    return client, data


def save_dataset(name: str, client: MetaseedClient, data: DatasetData) -> None:
    """Write a client's entities back under ``name``, keeping the record's fields."""
    data.entities = client.serialize()["entities"]
    repository().save(name, data)


def emit(value: Any) -> None:
    """Print a result as JSON, so a script can read what a person reads."""
    typer.echo(json.dumps(value, indent=2, default=str))


def parse_assignments(
    values: list[str] | None, *, as_json: bool = True
) -> dict[str, Any]:
    """``--set name=value`` pairs as a dictionary.

    A value that parses as JSON is used as JSON, so lists and numbers survive;
    anything else stays a string.

    Args:
        values: The raw ``name=value`` strings.
        as_json: False keeps every value as typed, for settings that are all
            strings: decoded and turned back into text, ``12.50`` became
            ``12.5`` and ``true`` became ``True`` (#833).

    Raises:
        typer.Exit: When an entry has no ``=``.
    """
    fields: dict[str, Any] = {}
    for raw in values or []:
        name, separator, value = raw.partition("=")
        if not separator:
            echo_error(f"'{raw}' is not name=value")
            raise typer.Exit(ExitCode.INPUT_ERROR)
        if not as_json:
            fields[name] = value
            continue
        try:
            fields[name] = json.loads(value)
        except json.JSONDecodeError:
            fields[name] = value
    return fields
