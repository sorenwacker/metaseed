"""Validating a dataset resolves its profile once, not once per record.

A validator that loads its profile by name asked the loader again for every
node: finding the profile file scans each specs directory and resolves two
paths there, so the 17 shipped examples spent 14 of 18 seconds in that lookup
(2026-12-12). Within one validation the profile cannot change -- every caller
builds a validator per run -- so the lookups must not grow with the records.
"""

from __future__ import annotations

from typing import Any

import pytest

from metaseed.specs.loader import SpecLoader
from metaseed.validators.dataset import DatasetValidator


class _NoService:
    """A term source that answers nothing, so no test reaches the network."""

    def get_term_sync(self, term_id: str) -> object | None:
        return None


def _studies(count: int) -> list[tuple[dict[str, Any], str]]:
    return [
        (
            {
                "identifier": f"INV-{n}",
                "title": f"test-investigation-{n}",
                "studies": [
                    {"identifier": f"STU-{n}", "title": f"test-study-{n}"},
                ],
            },
            "investigation",
        )
        for n in range(count)
    ]


def _lookups(monkeypatch: pytest.MonkeyPatch, records: int) -> int:
    validator = DatasetValidator("isa", "1.0", _NoService())
    calls = 0
    find = SpecLoader._find_profile_file

    def counting(self: SpecLoader, *args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        return find(self, *args, **kwargs)

    monkeypatch.setattr(SpecLoader, "_find_profile_file", counting)
    validator.validate_records(_studies(records))
    monkeypatch.undo()
    return calls


def test_the_profile_lookups_do_not_grow_with_the_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    one, twenty = _lookups(monkeypatch, 1), _lookups(monkeypatch, 20)

    assert twenty == one, f"1 record: {one} lookups, 20 records: {twenty}"
