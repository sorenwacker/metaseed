"""Moving a dataset to a newer version of its profile, in place.

A specification whose ISA Templates are on a SEEK changes only under a new
version, and the Spec Builder refuses to save, under a version a saved dataset
uses, a change that could make its records fail. This module is the one
implementation of the upgrade the web interface's **Upgrade to v<version>** and
``metaseed dataset upgrade`` run (docs/specification/system-specification.md,
*Upgrading a dataset to a newer version*).

:func:`plan_upgrade` says what an upgrade changes for one dataset: the values of
fields the newer version has no field for, which are dropped; the records the
newer version has no place for, which block it; and how many records will not
pass the newer version's checks, which keep their values.
:func:`upgrade_dataset` carries out a plan without blocking records.
"""

from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from metaseed.specs.loader import SpecLoader
from metaseed.specs.versioning import version_sort_key
from metaseed.wording import count_of

if TYPE_CHECKING:
    from metaseed.adapters import AdapterSwitch
    from metaseed.repositories.dataset_repository import DatasetData
    from metaseed.services.term_check import TermSource
    from metaseed.specs.schema import ProfileSpec


class UpgradeRefusedError(ValueError):
    """The upgrade would lose whole records; its message names them."""


@dataclass(frozen=True)
class DroppedValues:
    """The values of one field the newer version has no field for.

    Attributes:
        entity_type: The records' type.
        field: The field, as the dataset's version names it.
        count: How many records hold a value in it.
    """

    entity_type: str
    field: str
    count: int


@dataclass(frozen=True)
class UpgradePlan:
    """What upgrading one dataset to one newer version changes.

    Attributes:
        profile: The dataset's profile.
        from_version: The version the dataset is on.
        to_version: The newer version.
        dropped: Each field whose values the upgrade drops, in the order the
            dataset first holds them.
        blocking: The records the newer version has no place for, one message
            per type; any blocks the upgrade.
        failing_records: How many records will not pass the newer version's
            checks; they keep their values. Not counted while blocked.
    """

    profile: str
    from_version: str
    to_version: str
    dropped: tuple[DroppedValues, ...]
    blocking: tuple[str, ...]
    failing_records: int


def newer_versions(profile: str, version: str) -> list[str]:
    """The installed versions of ``profile`` newer than ``version``, oldest first.

    Ordered as the loader orders them (:func:`version_sort_key`): as numbers,
    so ``1.10`` is newer than ``1.9``, and a folder named like no version sorts
    before every real one, so it is never offered.
    """
    current = version_sort_key(version)
    installed = SpecLoader(profile=profile).list_versions(profile)
    return [v for v in installed if version_sort_key(v) > current]


def _is_empty(value: Any) -> bool:
    return value is None or value in ("", [], {})


def _fields_of(spec: ProfileSpec, entity_type: str) -> set[str]:
    return {field.name for field in spec.entities[entity_type].fields}


def _holders(spec: ProfileSpec) -> dict[str, set[str]]:
    """Each entity type -> the names of the fields that hold its records."""
    holders: dict[str, set[str]] = {}
    for entity in spec.entities.values():
        for field in entity.fields:
            if field.items:
                holders.setdefault(field.items, set()).add(field.name)
    return holders


def _without_lost_fields(record: dict[str, Any], kept: set[str]) -> dict[str, Any]:
    """The record without the fields the newer version lacks; ``_`` keys stay."""
    return {k: v for k, v in record.items() if k.startswith("_") or k in kept}


def plan_upgrade(
    data: DatasetData,
    to_version: str,
    term_source: TermSource | None = None,
    *,
    enabled: AdapterSwitch | None = None,
) -> UpgradePlan:
    """What upgrading ``data`` to ``to_version`` changes for its records.

    Args:
        data: The dataset, as stored or as the open session holds it.
        to_version: An installed version of the dataset's profile.
        term_source: Where the newer version's checks look up ontology terms;
            ``None`` uses the configured sources.
        enabled: The host's adapter switch, as for
            :meth:`~metaseed.api.client.MetaseedClient.validate`.

    Returns:
        The plan, for :func:`upgrade_dataset` and for showing before it runs.

    Raises:
        ValueError: If ``to_version`` is not an installed version newer than
            the dataset's.
    """
    if to_version not in newer_versions(data.profile, data.version):
        raise ValueError(
            f"{to_version} is not newer than {data.version}, or not an installed "
            f"version of {data.profile}"
        )
    spec = SpecLoader(profile=data.profile).load_profile(to_version, data.profile)
    holders = _holders(spec)
    dropped: Counter[tuple[str, str]] = Counter()
    homeless: Counter[tuple[str, str]] = Counter()
    for record in data.entities:
        entity_type = record.get("_type", "")
        parent_field = record.get("_parent_field")
        if entity_type not in spec.entities:
            homeless[(entity_type, f"version {to_version} has no {entity_type}")] += 1
            continue
        if parent_field and parent_field not in holders.get(entity_type, set()):
            reason = f"version {to_version} has no field {parent_field} to hold them"
            homeless[(entity_type, reason)] += 1
            continue
        kept = _fields_of(spec, entity_type)
        for name, value in record.items():
            if not name.startswith("_") and name not in kept and not _is_empty(value):
                dropped[(entity_type, name)] += 1
    blocking = tuple(
        f"{count_of(n, f'{entity_type} record')}: {reason}"
        for (entity_type, reason), n in homeless.items()
    )
    plan = UpgradePlan(
        profile=data.profile,
        from_version=data.version,
        to_version=to_version,
        dropped=tuple(DroppedValues(t, f, n) for (t, f), n in dropped.items()),
        blocking=blocking,
        failing_records=0,
    )
    if blocking:
        return plan
    failing = _failing_records(data, plan, term_source, enabled)
    return replace(plan, failing_records=failing)


def _failing_records(
    data: DatasetData,
    plan: UpgradePlan,
    term_source: TermSource | None,
    enabled: AdapterSwitch | None,
) -> int:
    """How many records of the upgraded dataset the newer version's checks fail."""
    from metaseed.api import MetaseedClient

    client = MetaseedClient(plan.profile, plan.to_version)
    client.load({"entities": _upgraded_entities(data, plan)})
    result = client.validate(term_source, enabled=enabled)
    return len({issue.entity_id for issue in result.issues if issue.entity_id})


def _upgraded_entities(data: DatasetData, plan: UpgradePlan) -> list[dict[str, Any]]:
    spec = SpecLoader(profile=plan.profile).load_profile(plan.to_version, plan.profile)
    return [
        _without_lost_fields(copy.deepcopy(record), _fields_of(spec, record["_type"]))
        for record in data.entities
    ]


def upgrade_dataset(data: DatasetData, plan: UpgradePlan) -> DatasetData:
    """``data`` on the plan's newer version, without the values it drops.

    Args:
        data: The dataset the plan was made for; it is left as it was.
        plan: The plan :func:`plan_upgrade` made for it.

    Returns:
        A copy of the dataset on the newer version.

    Raises:
        UpgradeRefusedError: If the plan has blocking records.
        ValueError: If the plan was made for another version of the dataset.
    """
    if plan.blocking:
        raise UpgradeRefusedError(
            f"Upgrading to {plan.to_version} would lose records: "
            + "; ".join(plan.blocking)
        )
    if (data.profile, data.version) != (plan.profile, plan.from_version):
        raise ValueError(
            f"The plan is for {plan.profile} {plan.from_version}, "
            f"the dataset is on {data.profile} {data.version}"
        )
    return replace(
        data, version=plan.to_version, entities=_upgraded_entities(data, plan)
    )
