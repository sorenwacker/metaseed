"""Dataset operations for the UI: persistence, import and validation.

Persistence and import use DatasetManagerFactory for dependency injection.
Validation asks the one validator, ``MetaseedClient.validate()``, about the
open dataset's facade.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from metaseed.repositories.dataset_repository import (
    DatasetRepository,
    dataset_data_from_saved,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from metaseed.api.schema import ValidationResult

    from .dataset_manager import DatasetManager, DatasetManagerFactory
    from .state import AppState

from contextvars import ContextVar, Token

# Context variable for request-scoped factory
_factory_var: ContextVar[DatasetManagerFactory | None] = ContextVar(
    "dataset_factory", default=None
)


def factory_token(
    factory: DatasetManagerFactory | None,
) -> Token[DatasetManagerFactory | None]:
    """Bind ``factory`` and return the token that restores what it replaced.

    For a caller that binds a factory for the duration of a block and must put
    the previous one back afterwards, rather than clearing it.

    Args:
        factory: The factory to bind, or None to unbind.

    Returns:
        The token to pass to :func:`reset_factory`.
    """
    return _factory_var.set(factory)


def reset_factory(token: Token[DatasetManagerFactory | None]) -> None:
    """Restore the factory that was bound before ``token`` was issued.

    Args:
        token: The token returned by :func:`factory_token`.
    """
    _factory_var.reset(token)


def set_factory(factory: DatasetManagerFactory | None) -> None:
    """Bind the factory this session's saves and loads go through.

    Called by whoever composes the application -- the web app, the MCP host, a
    test -- so that every path in the session writes to one repository. Passing
    None clears the binding, and the next resolution creates a private default.

    Args:
        factory: The factory to use, or None to unbind.
    """
    _factory_var.set(factory)


def _resolve_factory() -> DatasetManagerFactory:
    """The factory this session saves and loads through.

    Returns whatever was bound by :func:`set_factory`, and otherwise creates a
    private one and binds it. It does not look around for an owner: this module
    used to import the MCP server to ask whether an agent session was running,
    which made the interface depend on the agent layer, hid the dependency from
    every signature, and left a test no way to supply its own factory except by
    patching internals. The owner now pushes its factory in.

    Returns:
        The dataset factory to use for repository-backed operations.
    """
    factory = _factory_var.get()
    if factory is None:
        from .dataset_manager import DatasetManagerFactory

        factory = DatasetManagerFactory()
        _factory_var.set(factory)
    return factory


def validate_dataset_name(name: str) -> str | None:
    """Validate a dataset name.

    Args:
        name: Dataset name to validate.

    Returns:
        Error message if invalid, None if valid.
    """
    return DatasetRepository.validate_name(name)


def list_datasets() -> list[dict[str, Any]]:
    """List all saved datasets.

    Returns:
        List of dataset info dicts with name, profile, version, entity_count, modified.
    """
    repo = _resolve_factory().sync_repo
    return [asdict(d) for d in repo.list()]


def save_dataset(state: AppState, name: str) -> dict[str, Any]:
    """Save current state as a named dataset.

    Args:
        state: AppState to save.
        name: Dataset name.

    Returns:
        Dict with saved dataset info.

    Raises:
        ValueError: If name is invalid.
    """
    factory = _resolve_factory()
    manager = factory.get_manager(state)
    result = manager.save_dataset(name)
    return asdict(result)


def load_dataset(state: AppState, name: str) -> dict[str, Any]:
    """Load a dataset into the state.

    Args:
        state: AppState to load into.
        name: Dataset name to load.

    Returns:
        Dict with loaded dataset info.

    Raises:
        FileNotFoundError: If dataset doesn't exist.
        ValueError: If dataset is invalid.
    """
    factory = _resolve_factory()
    manager = factory.get_manager(state)
    result = manager.load_dataset(name)
    return asdict(result)


def read_dataset_file(raw: bytes | str) -> dict[str, Any]:
    """Parse an uploaded dataset file (JSON) into a payload for :func:`import_payload`.

    The expected shape matches a saved dataset file: an object with ``profile``
    and ``entities`` (a list), and optionally ``name``, ``version``,
    ``modified``, ``created`` and ``catalog_metadata``.

    Args:
        raw: Raw JSON content (bytes or str) from an uploaded file.

    Returns:
        The parsed payload.

    Raises:
        ValueError: If the content is not a JSON object.
    """
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("Dataset JSON must be an object")  # noqa: TRY004 - the import route reports a ValueError as a refused file
    return payload


def reopen_dataset(
    state: AppState, manager: DatasetManager, previous: str | None
) -> None:
    """Open again the dataset that was open before an import that was not saved.

    An import into a new dataset installs its record in the session before
    saving it. Left there unsaved, the record sat under the open dataset's name
    and the next edit's auto-save wrote it over that dataset (#674).

    Args:
        state: AppState the import was installed in.
        manager: The dataset manager the import saves through.
        previous: The dataset that was open before the import, if any.
    """
    if previous:
        manager.load_dataset(previous)
        set_current_dataset_name(state, previous)
    else:
        state.reset()


def import_file_into_dataset(
    state: AppState, name: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """Replace the open dataset's records with ``payload``'s and save it as ``name``.

    The toolbar's Import. A file of another profile or profile version is
    refused: the dataset would change profile under its own name. Anything that
    fails once the session has been replaced reloads the dataset from disk, so a
    refused import leaves the dataset as it was (#672).

    Args:
        state: AppState holding the open dataset ``name``.
        name: The open dataset, written with the imported records.
        payload: The parsed file, from :func:`read_dataset_file` or the workbook reader.

    Returns:
        Dict with the imported dataset info (name, profile, version, entity_count).

    Raises:
        ValueError: If the file's profile or version differs, or it cannot be loaded or saved.
    """
    own_version = state.version or state.get_or_create_facade().version
    profile = payload.get("profile")
    version = payload.get("version") or own_version
    if (profile, version) != (state.profile, own_version):
        raise ValueError(
            f"The file is a {profile} {version} dataset and {name} is "
            f"{state.profile} {own_version}; import it into a dataset of its profile."
        )
    manager = _resolve_factory().get_manager(state)
    try:
        info = import_payload(state, {**payload, "version": version})
        manager.save_dataset(name)
    except Exception:
        manager.load_dataset(name)
        raise
    set_current_dataset_name(state, name)
    return {**info, "name": name}


def import_file_as_new_dataset(
    state: AppState, file_name: str, payload: dict[str, Any]
) -> str:
    """Save ``payload`` as a new dataset named after ``file_name`` and open it.

    The dataset list's Import. The name is the file's stem, numbered when a
    dataset already has it, so no dataset is replaced. If the import fails the
    dataset that was open before is open again.

    Args:
        state: AppState the new dataset is opened in.
        file_name: The uploaded file's name.
        payload: The parsed dataset file, from :func:`read_dataset_file`.

    Returns:
        The new dataset's name.

    Raises:
        ValueError: If the file cannot be loaded or saved.
    """
    stem = file_name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    taken = [entry["name"] for entry in list_datasets()]
    name = free_dataset_name(_name_part(stem, 40) or "imported", taken)
    previous = get_current_dataset_name(state)
    manager = _resolve_factory().get_manager(state)
    try:
        import_payload(state, payload)
        set_current_dataset_name(state, name)
        manager.save_dataset(name)
    except Exception:
        reopen_dataset(state, manager, previous)
        raise
    return name


def import_payload(state: AppState, payload: dict[str, Any]) -> dict[str, Any]:
    """Install an already-parsed dataset payload into ``state``.

    Shared by the JSON and the Excel import, so both formats load through one
    code path. The session is replaced, not saved: the callers above save it.
    """
    profile = payload.get("profile")
    entities = payload.get("entities")
    if not profile or entities is None:
        raise ValueError("Dataset JSON must contain 'profile' and 'entities'")
    if not isinstance(entities, list):
        raise ValueError("Dataset 'entities' must be a list")  # noqa: TRY004 - the import route reports a ValueError as a refused file

    data = dataset_data_from_saved(
        payload, name="", profile=profile, version=payload.get("version") or ""
    )

    factory = _resolve_factory()
    manager = factory.get_manager(state)
    return asdict(manager.import_data(data))


class ImportSourceError(ValueError):
    """A source-database import could not be completed."""


class NoImporterError(ImportSourceError):
    """The profile declares no importer, so nothing could be fetched."""


class EmptyImportError(ImportSourceError):
    """The importer ran but the record held no metadata.

    Separate from :class:`NoImporterError` because the remedy differs: retype
    the accession rather than choose another profile.
    """


def import_from_source(state: AppState, profile: str, value: str) -> dict[str, Any]:
    """Import a public record into ``state`` through the adapter registry.

    Resolves the profile's registered importer (:func:`metaseed.adapters.
    import_action_for_profile`), runs it, and installs the result as the dataset
    being edited. Every host — the web UI route, the MCP tool — goes through
    here, so an import cannot behave differently depending on where it started.

    The state is replaced only once the import has produced entities: a wrong
    accession leaves the current dataset intact.

    Args:
        state: AppState the imported dataset replaces.
        profile: Profile to import into (e.g. ``"pride"``, ``"miappe"``).
        value: The single string the importer takes — an accession for the
            archives, a server URL for BrAPI.

    Returns:
        Dict with the imported ``profile``, ``version``, ``root_count`` and
        ``entity_count``.

    Raises:
        NoImporterError: If no installed adapter imports into ``profile``.
        EmptyImportError: If the importer returned no entities.
        ModuleNotFoundError: If the adapter's extra is not installed. Left to
            propagate: no host can install a package on the user's behalf.
    """
    from metaseed import adapters

    action = adapters.import_action_for_profile(profile)
    if action is None:
        importable = ", ".join(adapters.importable_profiles()) or "none"
        raise NoImporterError(
            f"No importer for profile '{profile}'. Importable profiles: {importable}."
        )

    client = action.resolve()(value)
    if not client.get_roots():
        raise EmptyImportError(
            f"'{value}' returned no {profile} metadata; nothing was imported."
        )

    state.profile = client.profile
    state.version = client.version
    # Adopt the importer's facade wholesale rather than replaying entities into
    # the old one: it already holds the validated nested structure, and
    # state.reset() would clear the entities that were just fetched.
    state.facade = client.facade
    state.editing_node_id = None
    state.invalidate_cache()

    return {
        "profile": client.profile,
        "version": client.version,
        "root_count": len(client.get_roots()),
        "entity_count": len(state.nodes_by_id),
    }


#: Identifiers one New Dataset submission takes; they are fetched in turn.
MAX_IMPORTED_AT_ONCE = 20

_NOT_NAME_CHARACTERS = re.compile(r"[^a-zA-Z0-9_-]+")


def _name_part(text: str, length: int) -> str:
    """``text`` reduced to the characters a dataset name may hold."""
    return _NOT_NAME_CHARACTERS.sub("_", text).strip("_-")[:length].strip("_-")


def imported_dataset_name(
    title: str, identifier: str, taken: Iterable[str]
) -> str | None:
    """The name an imported record is saved under, or ``None`` if none is free.

    The record's title names the dataset, else its identifier. Where that name
    is taken the identifier is appended; where that is taken too the record is
    already imported.

    Args:
        title: The title the root record carries at the repository.
        identifier: The accession or server URL the record was fetched by.
        taken: Names of the datasets that exist.

    Returns:
        A name :func:`validate_dataset_name` accepts, or ``None``.
    """
    taken = set(taken)
    tail = _name_part(identifier, 23)
    head = _name_part(title, 40) or tail
    for name in dict.fromkeys((head, f"{head}_{tail}")):
        if name and name not in taken and validate_dataset_name(name) is None:
            return name
    return None


def free_dataset_name(name: str, taken: Iterable[str]) -> str:
    """``name``, or ``name-2``, ``name-3`` and on: the first no dataset has.

    A name the application chooses itself must never be one in use: saving
    under it replaces that dataset (#656).
    """
    taken = set(taken)
    candidate, number = name, 1
    while candidate in taken:
        number += 1
        candidate = f"{name}-{number}"
    return candidate


def dataset_exists(name: str) -> bool:
    """Whether a saved dataset is called ``name``."""
    return any(d["name"] == name for d in list_datasets())


def source_did_not_answer(exc: Exception) -> bool:
    """Whether an import failed on the repository's availability, not the identifier."""
    try:
        import httpx
    except ModuleNotFoundError:  # an importer that does not use httpx raised it
        transport_error: tuple[type[Exception], ...] = ()
    else:
        transport_error = (httpx.TransportError,)
    if isinstance(exc, transport_error):
        return True
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return isinstance(status, int) and status >= HTTPStatus.INTERNAL_SERVER_ERROR


def import_as_new_dataset(state: AppState, profile: str, value: str) -> dict[str, Any]:
    """Import one record and save it as a dataset named by the record.

    Never raises for a failed import: the outcome says what happened, so a
    list of identifiers can be worked through whatever any one of them does.

    Args:
        state: AppState the imported dataset is installed in before saving.
        profile: Profile whose registered importer fetches the record.
        value: The accession or server URL.

    Returns:
        Dict with ``identifier``, ``status`` (``imported``, ``empty``,
        ``duplicate``, ``failed`` or ``not_checked``), and ``name`` or
        ``detail`` where the status has one.

    Raises:
        NoImporterError: If no installed adapter imports into ``profile``.
    """
    previous = get_current_dataset_name(state)
    try:
        import_from_source(state, profile, value)
    except NoImporterError:
        raise
    except EmptyImportError:
        return {"identifier": value, "status": "empty"}
    except Exception as exc:  # noqa: BLE001 - importers are plugins that may raise anything; reported per identifier
        status = "not_checked" if source_did_not_answer(exc) else "failed"
        return {"identifier": value, "status": status, "detail": str(exc)[:200]}

    roots = state.get_or_create_facade().get_roots()
    instance = roots[0].instance if roots else None
    data = instance.model_dump() if instance is not None else {}
    title = str(data.get("title") or "")
    name = imported_dataset_name(title, value, (d["name"] for d in list_datasets()))
    manager = _resolve_factory().get_manager(state)
    if name is None:
        reopen_dataset(state, manager, previous)
        return {"identifier": value, "status": "duplicate", "detail": title}
    try:
        set_current_dataset_name(state, name)
        manager.save_dataset(name)
    except Exception as exc:  # noqa: BLE001 - reported per identifier, as every other failure here
        reopen_dataset(state, manager, previous)
        return {"identifier": value, "status": "failed", "detail": str(exc)[:200]}
    return {"identifier": value, "status": "imported", "name": name}


def delete_dataset(name: str) -> bool:
    """Delete a dataset.

    Args:
        name: Dataset name to delete.

    Returns:
        True if deleted, False if not found.
    """
    repo = _resolve_factory().sync_repo
    return repo.delete(name)


def get_current_dataset_name(state: AppState) -> str | None:
    """Get the name of the currently loaded dataset, if any.

    This is stored in the state after a load operation.
    """
    return getattr(state, "_current_dataset", None)


def set_current_dataset_name(state: AppState, name: str | None) -> None:
    """Set the current dataset name in state."""
    state._current_dataset = name


def auto_save(
    state: AppState, factory: DatasetManagerFactory | None = None
) -> str | None:
    """Auto-save the current state.

    Saves to the current dataset if one is loaded, otherwise derives a name
    from the first entity's label (title, name, etc.).
    Notifies connected WebSocket clients of the change.

    Args:
        state: AppState to save.
        factory: The factory to save through. A caller serving a specific
            session passes its own, so the write lands in that session's
            repository; resolving ambiently here would send reads and writes to
            different places once a host serves more than one caller.

    Returns:
        None if the dataset was saved, otherwise the reason it was not.
    """
    factory = factory or _resolve_factory()
    manager = factory.get_manager(state)
    manager.current_dataset = get_current_dataset_name(state)
    save_error = manager.auto_save()
    set_current_dataset_name(state, manager.current_dataset)
    return save_error


def validate_open_dataset(state: AppState) -> ValidationResult:
    """What the one validator reports on the dataset open in ``state``.

    ``MetaseedClient.validate()``: the per-entity checks against the facade's
    own spec, then references, declared uniqueness and reference cycles
    (docs/specification/system-specification.md). The web UI still holds a
    facade rather than a client (ADR 008, step 3), so it is wrapped here, in
    the one module that already does, and nowhere else.
    """
    from metaseed.api.client import MetaseedClient

    return MetaseedClient.from_facade(state.get_or_create_facade()).validate()
