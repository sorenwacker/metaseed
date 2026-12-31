"""Dataset operations for the UI: persistence, import and validation.

Persistence goes through the ``DatasetManager`` the caller passes in; this
module never chooses a factory (#695).
Validation asks the one validator, ``MetaseedClient.validate()``, about the
open dataset's client.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from metaseed.adapters import EmptyImportError, NoImporterError, fetch_record
from metaseed.repositories.dataset_repository import (
    DatasetRepository,
    dataset_data_from_saved,
    free_dataset_name,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from metaseed.adapters import AdapterSwitch
    from metaseed.api.schema import ValidationResult
    from metaseed.services.term_check import TermSource
    from metaseed.session.dataset_manager import DatasetManager
    from metaseed.session.state import AppState
    from metaseed.upgrade import UpgradePlan


def validate_dataset_name(name: str) -> str | None:
    """Validate a dataset name.

    Args:
        name: Dataset name to validate.

    Returns:
        Error message if invalid, None if valid.
    """
    return DatasetRepository.validate_name(name)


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


def reopen_dataset(manager: DatasetManager, previous: str | None) -> None:
    """Open again the dataset that was open before an import that was not saved.

    An import into a new dataset installs its record in the session before
    saving it. Left there unsaved, the record sat under the open dataset's name
    and the next edit's auto-save wrote it over that dataset (#674).

    Args:
        manager: The manager of the session the import was installed in.
        previous: The dataset that was open before the import, if any.
    """
    if previous:
        manager.load_dataset(previous)
    else:
        manager.state.reset()


def import_file_into_dataset(
    manager: DatasetManager, name: str, payload: dict[str, Any]
) -> dict[str, Any]:
    """Replace the open dataset's records with ``payload``'s and save it as ``name``.

    The toolbar's Import. A file of another profile or profile version is
    refused: the dataset would change profile under its own name. Anything that
    fails once the session has been replaced reloads the dataset from disk, so a
    refused import leaves the dataset as it was (#672).

    Args:
        manager: The manager of the session holding the open dataset ``name``.
        name: The open dataset, written with the imported records.
        payload: The parsed file, from :func:`read_dataset_file` or the workbook reader.

    Returns:
        Dict with the imported dataset info (name, profile, version, entity_count).

    Raises:
        ValueError: If the file's profile or version differs, or it cannot be loaded or saved.
    """
    state = manager.state
    own_version = state.version or state.get_or_create_client().version
    profile = payload.get("profile")
    version = payload.get("version") or own_version
    if (profile, version) != (state.profile, own_version):
        raise ValueError(
            f"The file is a {profile} {version} dataset and {name} is "
            f"{state.profile} {own_version}; import it into a dataset of its profile."
        )
    try:
        info = import_payload(manager, {**payload, "version": version})
        manager.save_dataset(name)
    except Exception:
        manager.load_dataset(name)
        raise
    return {**info, "name": name}


def import_file_as_new_dataset(
    manager: DatasetManager, file_name: str, payload: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    """Save ``payload`` as a new dataset named after ``file_name`` and open it.

    The dataset list's Import. The name is the file's stem, numbered when a
    dataset already has it, so no dataset is replaced. If the import fails the
    dataset that was open before is open again.

    Args:
        manager: The manager of the session the new dataset is opened in.
        file_name: The uploaded file's name.
        payload: The parsed dataset file, from :func:`read_dataset_file`.

    Returns:
        The new dataset's name, and the import's info as :func:`import_payload`
        gives it, with the parent links it set and the references to no record.

    Raises:
        ValueError: If the file cannot be loaded or saved.
    """
    stem = file_name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    taken = [entry.name for entry in manager.list_datasets()]
    name = free_dataset_name(_name_part(stem, 40) or "imported", taken)
    previous = manager.current_dataset
    try:
        info = import_payload(manager, payload)
        manager.save_dataset(name)
    except Exception:
        reopen_dataset(manager, previous)
        raise
    return name, info


def import_payload(manager: DatasetManager, payload: dict[str, Any]) -> dict[str, Any]:
    """Install an already-parsed dataset payload into ``manager``'s session.

    Shared by the JSON and the Excel import, so both formats load through one
    code path. The session is replaced, not saved: the callers above save it.

    Returns:
        The imported dataset's info; under ``relinked`` each parent link the
        import set from the record that holds it (#879), and under
        ``unresolved`` each reference that names no record of the dataset
        (``MetaseedClient.unresolved_references``).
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

    relinked: list[str] = []
    info = manager.import_data(data, on_relink=lambda r: relinked.append(str(r)))
    return {
        **asdict(info),
        "relinked": relinked,
        "unresolved": manager.state.get_or_create_client().unresolved_references(),
    }


def import_from_source(
    state: AppState, profile: str, value: str, enabled: AdapterSwitch
) -> dict[str, Any]:
    """Import a public record into ``state`` through the adapter registry.

    Fetches through :func:`metaseed.adapters.fetch_record`, the step every
    host shares, and installs the result as the dataset being edited.

    The state is replaced only once the import has produced entities: a wrong
    accession leaves the current dataset intact.

    Args:
        state: AppState the imported dataset replaces.
        profile: Profile to import into (e.g. ``"pride"``, ``"miappe"``).
        value: The single string the importer takes — an accession for the
            archives, a server URL for BrAPI.
        enabled: The host's adapter enable switch; a disabled importer is
            not run.

    Returns:
        Dict with the imported ``profile``, ``version``, ``root_count`` and
        ``entity_count``.

    Raises:
        NoImporterError: If no installed and enabled adapter imports into
            ``profile``.
        EmptyImportError: If the importer returned no entities.
        ModuleNotFoundError: If the adapter's extra is not installed. Left to
            propagate: no host can install a package on the user's behalf.
    """
    client = fetch_record(profile, value, enabled=enabled)

    # Opened as a dataset of its own: what the session held before (its
    # catalogue card, unsaved rows) is not the record's (#693). The name stays,
    # for the import into the open, empty dataset; an import into a new one
    # names it afterwards. The importer's client is adopted wholesale: it
    # already holds the validated nested structure.
    state.open_dataset(
        client.profile,
        client.version,
        client=client,
        name=state.dataset_name,
    )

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


def import_as_new_dataset(
    manager: DatasetManager, profile: str, value: str, enabled: AdapterSwitch
) -> dict[str, Any]:
    """Import one record and save it as a dataset named by the record.

    Never raises for a failed import: the outcome says what happened, so a
    list of identifiers can be worked through whatever any one of them does.

    Args:
        manager: The manager of the session the record is installed in before saving.
        profile: Profile whose registered importer fetches the record.
        value: The accession or server URL.
        enabled: The host's adapter enable switch; a disabled importer is
            not run.

    Returns:
        Dict with ``identifier``, ``status`` (``imported``, ``empty``,
        ``duplicate``, ``failed`` or ``not_checked``), and ``name`` or
        ``detail`` where the status has one.

    Raises:
        NoImporterError: If no installed and enabled adapter imports into
            ``profile``.
    """
    state = manager.state
    previous = manager.current_dataset
    try:
        import_from_source(state, profile, value, enabled)
    except NoImporterError:
        raise
    except EmptyImportError:
        return {"identifier": value, "status": "empty"}
    except Exception as exc:  # noqa: BLE001 - importers are plugins that may raise anything; reported per identifier
        from metaseed.availability import service_did_not_answer

        status = "not_checked" if service_did_not_answer(exc) else "failed"
        return {"identifier": value, "status": status, "detail": str(exc)[:200]}

    roots = state.entity_tree
    data = dict(roots[0].data) if roots else {}
    title = str(data.get("title") or "")
    name = imported_dataset_name(
        title, value, (d.name for d in manager.list_datasets())
    )
    if name is None:
        reopen_dataset(manager, previous)
        return {"identifier": value, "status": "duplicate", "detail": title}
    try:
        manager.save_dataset(name)
    except Exception as exc:  # noqa: BLE001 - reported per identifier, as every other failure here
        reopen_dataset(manager, previous)
        return {"identifier": value, "status": "failed", "detail": str(exc)[:200]}
    return {"identifier": value, "status": "imported", "name": name}


def reopen_if_on_version(manager: DatasetManager, profile: str, version: str) -> bool:
    """Reopen the open dataset when ``profile`` ``version`` is the one it is on.

    The session's client keeps the specification the dataset was opened with,
    so a version the Spec Builder saves again reached the open dataset only
    after a restart (docs/specification/system-specification.md, *Pages in the
    web interface*). Reopened from its file, as the record forms' **Save**
    writes it.

    Returns:
        Whether the dataset was reopened.
    """
    state = manager.state
    name = state.dataset_name
    if name is None or state.profile.lower() != profile.lower():
        return False
    if state.get_or_create_client().version != version:
        return False
    manager.load_dataset(name)
    return True


def plan_saved_dataset_upgrade(
    manager: DatasetManager,
    name: str,
    to_version: str,
    term_source: TermSource,
    enabled: AdapterSwitch,
) -> UpgradePlan:
    """What upgrading the saved dataset ``name`` to ``to_version`` changes.

    Read from the stored file, which the record forms' **Save** writes; nothing
    is changed (docs/specification/system-specification.md, *Upgrading a
    dataset to a newer version*).
    """
    from metaseed.upgrade import plan_upgrade

    data = manager.repository.load(name)
    return plan_upgrade(data, to_version, term_source, enabled=enabled)


def upgrade_saved_dataset(
    manager: DatasetManager,
    name: str,
    to_version: str,
    term_source: TermSource,
    enabled: AdapterSwitch,
) -> UpgradePlan:
    """Upgrade the saved dataset ``name`` in place and reopen it.

    Raises:
        ValueError: If ``to_version`` is not a newer installed version, or the
            upgrade would lose whole records
            (:class:`~metaseed.upgrade.UpgradeRefusedError`).
    """
    from metaseed.upgrade import plan_upgrade, upgrade_dataset

    data = manager.repository.load(name)
    plan = plan_upgrade(data, to_version, term_source, enabled=enabled)
    manager.repository.save(name, upgrade_dataset(data, plan))
    manager.load_dataset(name)
    return plan


def validate_open_dataset(
    state: AppState, term_source: TermSource, enabled: AdapterSwitch
) -> ValidationResult:
    """What the one validator reports on the dataset open in ``state``.

    ``MetaseedClient.validate()``: the per-entity checks against the client's
    own spec, ontology terms included, then references, declared uniqueness
    and reference cycles (docs/specification/system-specification.md).

    Args:
        state: The session whose open dataset is validated.
        term_source: The term sources the host was composed with, which the
            ontology-term check asks.
        enabled: The host's adapter switch, so a disabled plugin's checks do
            not run.

    Returns:
        The issues, and what could not be checked as warnings.
    """
    return state.get_or_create_client().validate(term_source, enabled=enabled)
