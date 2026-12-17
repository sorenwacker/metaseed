"""Push and pull rules between this instance and a metaseed-hub.

Everything here is decided on data and reported before anything is sent:
what a push would create, replace or leave alone; where a pull lands. The
hub is reached only through the small :class:`HubApi` protocol, so the rules
are testable without a network and the UI shows exactly what these say.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cached_property
from itertools import chain, count
from typing import Any, Protocol

from metaseed.api.client import MetaseedClient
from metaseed.repositories.dataset_repository import DatasetData, dataset_name_from

# Suffix a pulled dataset gets when a differing local one holds its name.
PULLED_BESIDE_SUFFIX = "-hub"

DIRECTIONS = ("push", "pull")


class HubApi(Protocol):
    """What the sync needs from a hub client."""

    url: str

    def me(self) -> dict[str, str]: ...

    def list_datasets(self, tenant_id: str) -> list[dict[str, Any]]: ...

    def get_dataset(self, dataset_id: str) -> dict[str, Any]: ...

    def create_dataset(
        self,
        *,
        tenant_id: str,
        name: str,
        profile: str,
        version: str,
        data: dict[str, Any],
    ) -> dict[str, Any]: ...

    def update_dataset(
        self, dataset_id: str, *, data: dict[str, Any]
    ) -> dict[str, Any]: ...


def _entities_of(
    data: dict[str, Any], profile: str, version: str
) -> list[dict[str, Any]]:
    """The entities a stored hub payload holds, as a saved dataset holds them.

    The hub stores a dataset saved in its web interface as the tree
    ``MetaseedClient.serialize("tree")`` writes; one pushed from here may still
    hold the flat list. A tree is read with the loader that reads a saved
    dataset and written out as one is saved, so a parent link has the encoding
    a local dataset has and the two compare in one form (#824).

    Raises:
        ProfileNotFoundError: If the payload is a tree and its profile is not
            installed here.
    """
    if data.get("entities"):
        return list(data["entities"])
    tree = list(data.get("tree") or [])
    if not tree:
        return []
    client = MetaseedClient(profile, version)
    client.load({"tree": tree})
    entities: list[dict[str, Any]] = client.serialize()["entities"]
    return entities


def _tree_size(nodes: list[dict[str, Any]]) -> int:
    """How many entities a stored tree holds, read without its profile."""
    return sum(1 + _tree_size(list(n.get("children") or [])) for n in nodes)


@dataclass(frozen=True)
class HubRecord:
    """A hub dataset as the pull list shows it."""

    id: str
    name: str
    profile: str
    version: str
    data: dict[str, Any]
    """The stored payload: ``{"entities": [...]}`` or ``{"tree": [...]}``."""

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> HubRecord:
        """Build from one ``/api/datasets`` row."""
        return cls(
            id=row["id"],
            name=row["name"],
            profile=row["profile"],
            version=row["version"],
            data=row.get("data") or {},
        )

    @cached_property
    def entities(self) -> list[dict[str, Any]]:
        """The entities as a saved dataset holds them; needs the profile for a tree."""
        return _entities_of(self.data, self.profile, self.version)

    @property
    def entity_count(self) -> int:
        """How many entities the record holds, counted without its profile."""
        if self.data.get("entities"):
            return len(self.data["entities"])
        return _tree_size(list(self.data.get("tree") or []))


def _key(entity: dict[str, Any]) -> str:
    """How an entity is named in a push report: its type and identifier."""
    ident = next(
        (
            str(entity[k])
            for k in ("identifier", "id", "name", "title")
            if k in entity and entity[k] not in (None, "")
        ),
        "",
    )
    return f"{entity.get('_type', '?')} {ident}".strip()


def _take(remaining: Counter[str], canonical: str, sign: int) -> bool:
    """Consume one surplus copy of ``canonical`` on the side ``sign`` names.

    ``remaining`` holds local-minus-hub counts: positive for copies only the
    local dataset has, negative for copies only the hub has.
    """
    if remaining[canonical] * sign > 0:
        remaining[canonical] -= sign
        return True
    return False


def _canonical(entity: dict[str, Any]) -> str:
    return json.dumps(entity, sort_keys=True, default=str)


@dataclass
class PushPlan:
    """What a push would do, before it does it."""

    kind: str
    """``create`` (the hub lacks the name), ``identical`` or ``differs``."""
    remote_id: str | None = None
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    counts: dict[str, tuple[int, int]] = field(default_factory=dict)
    """Entity type -> (local count, hub count)."""


def plan_dataset_push(local: DatasetData, remote: dict[str, Any] | None) -> PushPlan:
    """Compare the local dataset with the hub's row of the same name.

    Args:
        local: The dataset as saved here.
        remote: The hub's row (``/api/datasets`` shape), or None when the hub
            has no dataset of that name.
    """
    if remote is None:
        return PushPlan(kind="create", added=[_key(e) for e in local.entities])
    theirs = HubRecord.from_row(remote).entities
    # Compared as multisets of whole entities, as a pull compares them: keyed
    # by report name, entities without an identifier collapsed onto one key
    # and a real difference between them was planned identical.
    only_mine = Counter(_canonical(e) for e in local.entities)
    only_mine.subtract(_canonical(e) for e in theirs)
    added_by = Counter(
        _key(e) for e in local.entities if _take(only_mine, _canonical(e), 1)
    )
    removed_by = Counter(_key(e) for e in theirs if _take(only_mine, _canonical(e), -1))
    # An entity whose report name is on both sides was changed, not swapped.
    changed_by = added_by & removed_by
    added = list((added_by - changed_by).elements())
    removed = list((removed_by - changed_by).elements())
    changed = list(changed_by)
    counts: dict[str, tuple[int, int]] = {}
    for t in sorted({e.get("_type", "?") for e in [*local.entities, *theirs]}):
        counts[t] = (
            sum(1 for e in local.entities if e.get("_type") == t),
            sum(1 for e in theirs if e.get("_type") == t),
        )
    kind = "identical" if not (added or removed or changed) else "differs"
    return PushPlan(
        kind=kind,
        remote_id=remote["id"],
        added=added,
        changed=changed,
        removed=removed,
        counts=counts,
    )


def provenance(hub: HubApi, *, direction: str) -> dict[str, str]:
    """Where a dataset came from or went: the hub, the account, when.

    Raises:
        ValueError: If ``direction`` is not ``push`` or ``pull``.
    """
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {DIRECTIONS}, not {direction!r}")
    me = hub.me()
    return {
        "hub": hub.url,
        "account": me.get("email", ""),
        "direction": direction,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


@dataclass
class PushOutcome:
    """What a push did."""

    kind: str
    """``create``, ``replaced``, ``identical``, or ``differs`` (not sent)."""
    plan: PushPlan
    remote_id: str | None = None
    provenance: dict[str, str] | None = None


def find_remote_by_name(hub: HubApi, name: str) -> dict[str, Any] | None:
    """The hub's dataset of this name in the caller's tenant, if any."""
    tenant_id = hub.me()["tenant_id"]
    for row in hub.list_datasets(tenant_id):
        if row["name"] == name:
            return hub.get_dataset(row["id"])
    return None


def push_dataset(
    hub: HubApi, local: DatasetData, *, replace: bool = False
) -> PushOutcome:
    """Push ``local`` to the hub.

    A name the hub lacks is created; identical content is not sent; differing
    content is sent only with ``replace``.

    Args:
        hub: The hub client.
        local: The dataset as saved here.
        replace: Replace a differing hub dataset of the same name.
    """
    remote = find_remote_by_name(hub, local.name)
    plan = plan_dataset_push(local, remote)
    data = {"entities": list(local.entities)}
    if plan.kind == "create":
        row = hub.create_dataset(
            tenant_id=hub.me()["tenant_id"],
            name=local.name,
            profile=local.profile,
            version=local.version,
            data=data,
        )
        return PushOutcome("create", plan, row["id"], provenance(hub, direction="push"))
    if plan.kind == "identical" or not replace:
        return PushOutcome(plan.kind, plan, plan.remote_id)
    if plan.remote_id is None:
        raise ValueError(f"A {plan.kind!r} push plan names no hub dataset to replace")
    hub.update_dataset(plan.remote_id, data=data)
    return PushOutcome(
        "replaced", plan, plan.remote_id, provenance(hub, direction="push")
    )


@dataclass(frozen=True)
class PullTarget:
    """Where a pulled dataset lands."""

    kind: str
    """``new`` (under the record's name), ``identical`` (a local dataset
    already holds it: nothing to write), or ``beside`` (under a ``-hub`` name,
    next to a differing dataset)."""
    name: str


def dataset_pull_target(record: HubRecord, store: Any) -> PullTarget:
    """Decide the name ``record`` is saved under in ``store``.

    A pull never writes over a dataset it did not come from. The record's own
    name comes first -- made into one the store can hold when it is not, since
    a hub name may carry a space or a slash -- then ``<name>-hub``,
    ``<name>-hub-2`` and on. The first of these no dataset has is where a
    pull lands; one holding the record's content already is where it is.

    Args:
        record: The hub dataset to pull.
        store: The local dataset repository.

    Returns:
        ``new`` under the record's name, ``beside`` under a ``-hub`` name, or
        ``identical`` with the name of the dataset that already holds it.
    """
    base = record.name
    if store.validate_name(base):
        base = dataset_name_from(base, fallback="hub-dataset")
    beside = f"{base}{PULLED_BESIDE_SUFFIX}"
    candidates = chain([base, beside], (f"{beside}-{n}" for n in count(2)))
    name = next(
        c for c in candidates if not store.exists(c) or _holds(store.load(c), record)
    )
    if store.exists(name):
        return PullTarget("identical", name)
    return PullTarget("new" if name == base else "beside", name)


def _holds(local: DatasetData, record: HubRecord) -> bool:
    """Whether ``local`` is ``record``: the same entities, profile and version."""
    # Profile and version first: reading a tree needs its profile installed,
    # and a dataset under another profile is not this one either way.
    if (local.profile, local.version) != (record.profile, record.version):
        return False
    mine = sorted(_canonical(e) for e in local.entities)
    theirs = sorted(_canonical(e) for e in record.entities)
    return mine == theirs


def pull_dataset(hub: HubApi, record: HubRecord, store: Any) -> PullTarget:
    """Save ``record`` locally where :func:`dataset_pull_target` puts it.

    Nothing is written when a local dataset already holds the record. The saved
    dataset is stamped with where it came from.

    Args:
        hub: The hub the record was read from.
        record: The hub dataset to pull.
        store: The local dataset repository.

    Returns:
        Where the record landed.

    Raises:
        ProfileNotFoundError: If the record is a tree and its profile is not
            installed here; nothing is saved.
    """
    target = dataset_pull_target(record, store)
    if target.kind == "identical":
        return target
    data = DatasetData(
        name=target.name,
        profile=record.profile,
        version=record.version,
        entities=list(record.entities),
    )
    data.hub = provenance(hub, direction="pull")
    store.save(target.name, data)
    return target


def profile_missing_message(record: HubRecord, *, where: str) -> str:
    """Why ``record`` cannot be pulled, and where to get its profile.

    Args:
        record: The hub dataset whose profile is not installed here.
        where: The control or command that pulls a hub profile.
    """
    return (
        f"{record.name!r} uses the profile {record.profile} {record.version}, "
        f"which is not installed here. Pull it first under {where}."
    )


def list_hub_datasets(hub: HubApi) -> list[HubRecord]:
    """The caller's hub datasets, for the pull list."""
    tenant_id = hub.me()["tenant_id"]
    return [HubRecord.from_row(row) for row in hub.list_datasets(tenant_id)]
