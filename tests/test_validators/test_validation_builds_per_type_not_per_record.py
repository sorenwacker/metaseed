"""A validation builds each type's rule engine and constraint model once.

Both depend on the entity type alone, yet the validator built them again for
every record: after the profile lookup was fixed, the per-record Pydantic model
was 1.9 of the 3.0 seconds the 17 shipped examples took (2026-12-12). Neither
keeps state between records -- the engine holds its rules, each rule its
configuration -- so one per type gives the same results.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from metaseed.models import factory
from metaseed.validators import engine
from metaseed.validators.dataset import DatasetValidator


class _NoService:
    """A term source that answers nothing, so no test reaches the network."""

    def get_term_sync(self, term_id: str) -> object | None:
        return None


def _investigation(tmp_path: Path, studies: list[dict[str, Any]]) -> Path:
    """An investigation file holding ``studies``; each study is one node."""
    path = tmp_path / f"test-{len(studies)}-studies.yaml"
    record = {"identifier": "INV-1", "title": "test-investigation", "studies": studies}
    path.write_text(yaml.safe_dump(record))
    return path


def _studies(count: int) -> list[dict[str, Any]]:
    return [
        {"identifier": f"STU-{n}", "title": f"test-study-{n}"} for n in range(count)
    ]


def _builds(monkeypatch: pytest.MonkeyPatch, path: Path) -> dict[str, int]:
    validator = DatasetValidator("isa", "1.0", _NoService())
    counts = {"engines": 0, "models": 0}

    def counting(name: str, original: Any) -> Any:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            counts[name] += 1
            return original(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(
        engine,
        "build_engine_for_entity",
        counting("engines", engine.build_engine_for_entity),
    )
    monkeypatch.setattr(
        factory,
        "create_model_from_spec",
        counting("models", factory.create_model_from_spec),
    )
    validator.validate_file(path)
    monkeypatch.undo()
    return counts


def test_engines_and_models_do_not_grow_with_the_records(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    one = _builds(monkeypatch, _investigation(tmp_path, _studies(1)))
    twenty = _builds(monkeypatch, _investigation(tmp_path, _studies(20)))

    assert one["engines"] and one["models"], f"nothing was built: {one}"
    assert twenty == one, f"1 study: {one}, 20 studies: {twenty}"


def test_a_reused_type_gives_the_same_errors_as_a_fresh_validator(
    tmp_path: Path,
) -> None:
    """Sharing a type's engine and model must not carry one record into the next."""
    bad = {"identifier": "STU-bad", "title": 7, "submission_date": "not a date"}
    good = _studies(3)

    shared = DatasetValidator("isa", "1.0", _NoService()).validate_file(
        _investigation(tmp_path, [*good, bad, *good])
    )
    alone = DatasetValidator("isa", "1.0", _NoService()).validate_file(
        _investigation(tmp_path, [bad])
    )

    def about(result: Any, index: int) -> list[tuple[str, str]]:
        prefix = f"studies[{index}]."
        return sorted(
            (e.field.removeprefix(prefix), e.message)
            for e in result.errors
            if e.field.startswith(prefix)
        )

    assert about(alone, 0), alone.errors
    assert about(shared, len(good)) == about(alone, 0)
