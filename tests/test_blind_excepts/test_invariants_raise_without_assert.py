"""A broken invariant raises a named error, not an ``AssertionError`` (#626).

Each of these was an ``assert``. Under ``python -O`` the check disappeared and
the code went on with ``None``; with it, the caller met an ``AssertionError``
that says nothing about what was wrong.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException


def test_an_entity_asked_for_with_no_spec_in_progress_is_a_400() -> None:
    from metaseed.ui.spec_builder.access import require_entity
    from metaseed.ui.spec_builder.state import SpecBuilderState

    with pytest.raises(HTTPException) as refused:
        require_entity(SpecBuilderState(), "Investigation")

    assert refused.value.status_code == 400


def test_applying_a_repair_that_was_never_planned_is_refused(tmp_path: Path) -> None:
    from metaseed.cli.migrate_specs import Outcome, SpecVersionMigration, _apply

    migration = SpecVersionMigration(
        path=tmp_path / "profile.yaml",
        old_version="v1",
        new_version="1.0",
        outcome=Outcome.REPAIRABLE,
        lossy=False,
        reason="test",
    )

    with pytest.raises(ValueError, match="no rewrite"):
        _apply(migration)


def test_replacing_a_hub_dataset_the_plan_does_not_name_is_refused(
    monkeypatch,
) -> None:
    from metaseed.hub import sync
    from metaseed.repositories.dataset_repository import DatasetData

    monkeypatch.setattr(sync, "find_remote_by_name", lambda _hub, _name: {})
    monkeypatch.setattr(
        sync, "plan_dataset_push", lambda _l, _r: sync.PushPlan(kind="differs")
    )
    local = DatasetData(name="test-push", profile="isa", version="1.0", entities=[])

    with pytest.raises(ValueError, match="names no hub dataset"):
        sync.push_dataset(SimpleNamespace(), local, replace=True)
