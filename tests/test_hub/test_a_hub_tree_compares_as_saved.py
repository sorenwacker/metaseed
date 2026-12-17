"""A hub dataset is compared in the form the library saves a dataset in (#824).

The hub stores a dataset as the tree ``MetaseedClient.serialize("tree")``
writes. Reading it back, the sync module flattened the tree itself and named
every parent by record id, while a saved dataset names a parent by its
identifier where that is unique, so an unchanged dataset planned as changed and
pulled beside itself.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.builtin_specs import shipped_example_files

from metaseed import MetaseedClient
from metaseed.examples import read_example
from metaseed.hub.sync import HubRecord, dataset_pull_target, plan_dataset_push
from metaseed.repositories.dataset_repository import DatasetData
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository


def _row(client: MetaseedClient, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "d1",
        "name": "test-hub-tree",
        "profile": client.profile,
        "version": client.version,
        "data": payload,
    }


def _saved(client: MetaseedClient) -> DatasetData:
    return DatasetData(
        name="test-hub-tree",
        profile=client.profile,
        version=client.version,
        entities=client.serialize()["entities"],
    )


def _trial() -> tuple[MetaseedClient, Any]:
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    client.create_entity("Study", {"unique_id": "S-1", "title": "S"}, parent_id=inv.id)
    return client, inv


def test_an_unchanged_tree_plans_identical() -> None:
    client, _ = _trial()

    plan = plan_dataset_push(_saved(client), _row(client, client.serialize("tree")))

    assert plan.kind == "identical", plan


def test_pulling_an_unchanged_tree_finds_the_local_copy(tmp_path: Path) -> None:
    client, _ = _trial()
    store = FilesystemDatasetRepository(datasets_dir=tmp_path)
    store.save("test-hub-tree", _saved(client))

    target = dataset_pull_target(
        HubRecord.from_row(_row(client, client.serialize("tree"))), store
    )

    assert (target.kind, target.name) == ("identical", "test-hub-tree")


def test_a_child_under_another_parent_still_differs() -> None:
    client = MetaseedClient("miappe", "1.2")
    first = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    second = client.create_entity("Investigation", {"unique_id": "INV-2", "title": "U"})
    study = client.create_entity(
        "Study", {"unique_id": "S-1", "title": "S"}, parent_id=first.id
    )
    local = _saved(client)
    client.delete_entity(study.id)
    client.create_entity(
        "Study", {"unique_id": "S-1", "title": "S"}, parent_id=second.id
    )

    plan = plan_dataset_push(local, _row(client, client.serialize("tree")))

    assert plan.kind == "differs"


def test_the_pull_list_counts_a_tree_whose_profile_is_not_installed() -> None:
    row = {
        "id": "d1",
        "name": "test-elsewhere",
        "profile": "test-not-installed",
        "version": "1.0",
        "data": {
            "tree": [
                {
                    "id": "a",
                    "entity_type": "Thing",
                    "data": {},
                    "children": [
                        {"id": "b", "entity_type": "Part", "data": {}, "children": []}
                    ],
                }
            ]
        },
    }

    assert HubRecord.from_row(row).entity_count == 2


def _examples() -> list[str]:
    return sorted(
        {f"{p.parent.parent.name}/{p.parent.name}" for p in shipped_example_files()}
    )


@pytest.mark.parametrize("key", _examples())
def test_a_hub_tree_reads_as_the_library_saves_it(key: str) -> None:
    """For every shipped example: one form, whichever way the hub stored it."""
    profile, version = key.split("/", 1)
    example = read_example(profile, version)
    client = MetaseedClient(profile, version)
    client.load_nested(example.document, example.root_entity)

    record = HubRecord.from_row(_row(client, client.serialize("tree")))

    assert record.entities == client.serialize()["entities"]


ELSEWHERE_ROW = {
    "id": "d9",
    "name": "test-hub-tree",
    "profile": "test-not-installed",
    "version": "1.0",
    "data": {"tree": [{"id": "a", "entity_type": "Thing", "data": {}, "children": []}]},
}


class _Hub:
    url = "https://hub.test"

    def me(self) -> dict[str, str]:
        return {"email": "me@example.org", "tenant_id": "t1"}


def test_a_pull_refuses_a_tree_whose_profile_is_not_installed(tmp_path: Path) -> None:
    from metaseed.api.errors import ProfileNotFoundError
    from metaseed.hub.sync import pull_dataset

    store = FilesystemDatasetRepository(datasets_dir=tmp_path)

    with pytest.raises(ProfileNotFoundError, match="test-not-installed"):
        pull_dataset(_Hub(), HubRecord.from_row(ELSEWHERE_ROW), store)

    assert not store.exists("test-hub-tree")


def test_a_pull_saves_the_tree_as_the_library_saves_it(tmp_path: Path) -> None:
    from metaseed.hub.sync import pull_dataset

    client, _ = _trial()
    store = FilesystemDatasetRepository(datasets_dir=tmp_path)

    target = pull_dataset(
        _Hub(), HubRecord.from_row(_row(client, client.serialize("tree"))), store
    )

    saved = store.load(target.name)
    assert saved.entities == client.serialize()["entities"]
    assert saved.hub is not None and saved.hub["direction"] == "pull"


def test_the_pull_list_reads_past_a_record_whose_profile_is_not_installed(
    tmp_path: Path,
) -> None:
    # A local dataset of the same name under another profile: no need to read
    # the record to know it is not the same dataset.
    client, _ = _trial()
    store = FilesystemDatasetRepository(datasets_dir=tmp_path)
    store.save("test-hub-tree", _saved(client))

    target = dataset_pull_target(HubRecord.from_row(ELSEWHERE_ROW), store)

    assert target.kind == "beside"


def test_only_the_library_stamps_a_pull() -> None:
    """One pull: the web route and the CLI command each built and saved their own."""
    src = Path(__file__).resolve().parents[2] / "src" / "metaseed"
    stamping = sorted(
        str(path.relative_to(src))
        for path in src.rglob("*.py")
        if 'direction="pull"' in path.read_text(encoding="utf-8")
    )

    assert stamping == ["hub/sync.py"]
