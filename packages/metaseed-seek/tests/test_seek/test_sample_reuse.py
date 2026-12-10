"""A sample is reused by title only when its values agree (#536).

The sync finds a sample by its Sample Type and title, so a second push makes no
copies. It used to reuse whatever carried the title, so two rows of one push
with one title but different values collapsed into one sample and the second
row's values were dropped without a word.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from metaseed import MetaseedClient
from metaseed.seek.sync import sync_dataset_to_seek

from .test_sync import _FakeSeek


def _sources(*organisms: str) -> MetaseedClient:
    """A Study with one Source per organism, all titled ``source-1``."""
    client = MetaseedClient("seek-ready-template", "3.0")
    inv = client.create_entity(
        "Investigation", {"identifier": "INV1", "title": "Inv"}, skip_validation=True
    )
    study = client.create_entity(
        "Study",
        {"identifier": "STU1", "title": "Study one"},
        parent_id=inv.id,
        skip_validation=True,
    )
    for organism in organisms:
        client.create_entity(
            "Source",
            {"source_name": "source-1", "organism": organism},
            parent_id=study.id,
            skip_validation=True,
        )
    return client


def _samples(seek: _FakeSeek) -> list[dict[str, Any]]:
    return [payload for kind, payload in seek.calls if kind == "sample"]


def test_identical_rows_of_one_title_become_one_sample() -> None:
    seek = _FakeSeek()

    result = sync_dataset_to_seek(
        seek, _sources("Arabidopsis thaliana", "Arabidopsis thaliana"), project_id="1"
    )

    assert len(_samples(seek)) == 1
    assert len(result.reused) == 1
    assert result.skipped == []


def test_rows_of_one_title_with_other_values_are_not_merged() -> None:
    seek = _FakeSeek()

    result = sync_dataset_to_seek(
        seek, _sources("Arabidopsis thaliana", "Oryza sativa"), project_id="1"
    )

    assert len(_samples(seek)) == 1
    assert result.reused == {}
    (reason,) = [reason for _, reason in result.skipped]
    assert "source-1" in reason
    assert "Oryza sativa" in reason and "Arabidopsis thaliana" in reason


@dataclass
class _SeekWithASample(_FakeSeek):
    """A SEEK on which an earlier push left one sample titled ``source-1``."""

    stored: dict[str, Any] = field(default_factory=dict)

    def find_sample_id_by_title(self, title: str, *, sample_type_id: str) -> str | None:
        return "900" if title == "source-1" else None

    def sample_values(self, sample_id: str) -> dict[str, Any]:
        assert sample_id == "900"
        return dict(self.stored)


def _sent_values(organism: str) -> dict[str, Any]:
    seek = _FakeSeek()
    sync_dataset_to_seek(seek, _sources(organism), project_id="1")
    (sample,) = _samples(seek)
    return dict(sample["data"])


def test_a_sample_from_an_earlier_push_is_reused_when_its_values_agree() -> None:
    seek = _SeekWithASample(stored=_sent_values("Arabidopsis thaliana"))

    result = sync_dataset_to_seek(
        seek, _sources("Arabidopsis thaliana"), project_id="1"
    )

    assert _samples(seek) == []
    assert list(result.reused.values()) == ["900"]
    assert result.skipped == []


def test_a_sample_from_an_earlier_push_with_other_values_is_not_reused() -> None:
    seek = _SeekWithASample(stored=_sent_values("Oryza sativa"))

    result = sync_dataset_to_seek(
        seek, _sources("Arabidopsis thaliana"), project_id="1"
    )

    assert _samples(seek) == []
    assert result.reused == {}
    (reason,) = [reason for _, reason in result.skipped]
    assert "source-1" in reason and "Oryza sativa" in reason
