"""A dataset moves to a newer version of its profile, in place (261231).

A specification whose ISA Templates are on a SEEK changes only under a new
version, and the Spec Builder refuses a change that could make a saved
dataset's records fail under the version it uses; a dataset stayed on the old
version. See docs/specification/system-specification.md, *Upgrading a dataset
to a newer version*.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from metaseed.repositories.dataset_repository import DatasetData
from metaseed.upgrade import (
    UpgradeRefusedError,
    newer_versions,
    plan_upgrade,
    upgrade_dataset,
)

PROFILE = "test-trial"


def _field(name: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "type": "string", "example": "x", **more}


def _version(version: str) -> dict[str, Any]:
    """The test profile at ``version``: 1.0 the first, 2.0 and 3.0 changed."""
    trial = [_field("title", required=True, is_identifier=True), _field("note")]
    plot = [_field("plot_id", required=True, is_identifier=True), _field("watering")]
    plot.append(_field("soil"))
    entities: dict[str, Any] = {
        "Trial": {"description": "A trial.", "fields": trial},
        "Plot": {"description": "A plot.", "fields": plot},
    }
    trial.append({"name": "plots", "type": "list", "items": "Plot"})
    if version != "1.0":
        # 2.0: the note and the soil are gone, the watering is required.
        trial[:] = [f for f in trial if f["name"] != "note"]
        plot[:] = [
            _field("plot_id", required=True, is_identifier=True),
            _field("watering", required=True),
        ]
    if version == "3.0":
        # 3.0: no plots at all.
        del entities["Plot"]
        trial[:] = [f for f in trial if f["name"] != "plots"]
    return {
        "name": PROFILE,
        "version": version,
        "display_name": "Test trial",
        "root_entity": "Trial",
        "entities": entities,
    }


def install(root: Path, monkeypatch, versions: tuple[str, ...]) -> None:
    """These versions of the test profile, as user specifications under ``root``."""
    monkeypatch.setenv("XDG_DATA_HOME", str(root))
    for version in versions:
        folder = root / "metaseed" / "specs" / PROFILE / version
        folder.mkdir(parents=True)
        (folder / "profile.yaml").write_text(yaml.safe_dump(_version(version)))


@pytest.fixture
def installed(tmp_path: Path, monkeypatch) -> Path:
    """Versions 1.0, 2.0 and 3.0 of the test profile."""
    install(tmp_path, monkeypatch, ("1.0", "2.0", "3.0"))
    return tmp_path


def dataset() -> DatasetData:
    """A trial on 1.0 with a note, and two plots with a soil, one unwatered."""
    from metaseed.api import MetaseedClient

    client = MetaseedClient(PROFILE, "1.0")
    trial = client.create_entity("Trial", {"title": "T1", "note": "first season"})
    plots = (
        {"plot_id": "P1", "watering": "drought", "soil": "clay"},
        {"plot_id": "P2", "soil": "sand"},
    )
    for plot in plots:
        client.create_entity("Plot", plot, parent_id=trial.id)
    return DatasetData(
        name="test-trial-upgrade",
        profile=PROFILE,
        version="1.0",
        entities=client.serialize()["entities"],
    )


def _values(data: DatasetData, entity_type: str, field: str) -> list[Any]:
    return [e.get(field) for e in data.entities if e["_type"] == entity_type]


def test_the_newer_versions_are_offered_in_numeric_order(installed) -> None:
    assert newer_versions(PROFILE, "1.0") == ["2.0", "3.0"]
    assert newer_versions(PROFILE, "3.0") == []


def test_a_stray_folder_beside_the_versions_is_not_offered(installed) -> None:
    # The loader lists any folder holding a profile file; the toolbar asks
    # this on every dataset of the profile, so a folder named like no version
    # must neither be offered nor break it.
    stray = installed / "metaseed" / "specs" / PROFILE / "draft"
    stray.mkdir()
    (stray / "profile.yaml").write_text(yaml.safe_dump(_version("2.0")))

    assert newer_versions(PROFILE, "1.0") == ["2.0", "3.0"]


def test_the_plan_lists_the_values_dropped_and_the_records_that_will_fail(
    installed,
) -> None:
    plan = plan_upgrade(dataset(), "2.0")

    assert [(d.entity_type, d.field, d.count) for d in plan.dropped] == [
        ("Trial", "note", 1),
        ("Plot", "soil", 2),
    ]
    assert plan.failing_records == 1
    assert plan.blocking == ()


def test_the_upgrade_drops_the_listed_values_and_keeps_the_rest(installed) -> None:
    data = dataset()

    upgraded = upgrade_dataset(data, plan_upgrade(data, "2.0"))

    assert upgraded.version == "2.0"
    assert _values(upgraded, "Trial", "note") == [None]
    assert _values(upgraded, "Plot", "soil") == [None, None]
    assert _values(upgraded, "Plot", "watering") == ["drought", None]
    assert data.version == "1.0", "the dataset given is left as it was"


def test_a_record_type_the_newer_version_lacks_blocks_the_upgrade(installed) -> None:
    data = dataset()
    plan = plan_upgrade(data, "3.0")

    assert plan.blocking == ("2 Plot records: version 3.0 has no Plot",)
    with pytest.raises(UpgradeRefusedError, match="2 Plot records"):
        upgrade_dataset(data, plan)


def test_only_a_newer_version_is_an_upgrade(installed) -> None:
    with pytest.raises(ValueError, match=r"not newer than 1\.0"):
        plan_upgrade(dataset(), "1.0")


def test_the_command_reports_then_writes_with_apply(installed) -> None:
    from metaseed.cli.app import app
    from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository

    repo = FilesystemDatasetRepository()
    repo.save("test-trial-upgrade", dataset())
    runner = CliRunner()

    report = runner.invoke(
        app, ["dataset", "upgrade", "test-trial-upgrade", "--to", "2.0"]
    )

    assert report.exit_code == 0, report.output
    assert "Trial.note: 1 value dropped" in report.output
    assert repo.load("test-trial-upgrade").version == "1.0"

    applied = runner.invoke(
        app, ["dataset", "upgrade", "test-trial-upgrade", "--to", "2.0", "--apply"]
    )

    assert applied.exit_code == 0, applied.output
    stored = repo.load("test-trial-upgrade")
    assert stored.version == "2.0"
    assert _values(stored, "Plot", "soil") == [None, None]
