"""A push counts what it creates, and its progress reaches the total (#820).

``created_count`` was derived as everything touched minus the reuse ledger.
A reused Registered Data file sits in the ledger but in no per-kind count, and
streams were in neither, so a re-push that created records could report 0
(review R078). A reused Investigation returned before the progress counter
advanced, so a re-push never reached its total (review R080). See
docs/guides/seek-export.md (the re-push paragraph).
"""

from __future__ import annotations

from typing import Any

from metaseed import MetaseedClient
from metaseed.seek.sync import sync_dataset_to_seek

from .test_extended_metadata import _dataset, _seek
from .test_sync import _FakeSeek
from .test_template_bound import _holding

#: The fake's call kinds that are a record created on SEEK.
_CREATING = {
    "investigation",
    "study",
    "assay",
    "stream",
    "sample_type",
    "sample",
    "data_file",
    "sop",
}


def _created_on(seek: _FakeSeek) -> list[str]:
    return [kind for kind, _ in seek.calls if kind in _CREATING]


def _holding_all(first: _FakeSeek, result: Any) -> _FakeSeek:
    """``_holding``, with the placeholder Sample Type and Extended Metadata too."""
    second = _holding(first, result)
    second.emt_ids, second.emt_attributes = first.emt_ids, first.emt_attributes
    held = {c["title"] for kind, c in first.calls if kind == "sample_type"}

    def find(title: str, *, project_id: str | None = None) -> str | None:
        # Any id serves: the placeholder only gets a new Study past validation.
        return "held-placeholder" if title in held else None

    second.find_sample_type_id_by_title = find  # type: ignore[method-assign]
    return second


def _re_push_adding_an_assay() -> tuple[_FakeSeek, Any, list[tuple[int, int]]]:
    """Re-push with a new Assay whose Registered Data file is already on SEEK."""
    c = _dataset()
    first = _seek()
    result = sync_dataset_to_seek(first, c, project_id="1")
    assert not result.errors, result.errors
    _add_assay(c)
    second = _holding_all(first, result)
    second.existing_data_files["scanner.json"] = "900"
    progress: list[tuple[int, int]] = []
    again = sync_dataset_to_seek(
        second, c, project_id="1", on_progress=lambda *p: progress.append(p)
    )
    assert not again.errors, again.errors
    return second, again, progress


def _add_assay(c: MetaseedClient) -> None:
    study = next(iter(c.get_tree()[0].children))
    c.create_entity(
        "Assay",
        {
            "identifier": "A2",
            "title": "assay two",
            "trait": "width",
            "instrument_metadata": "https://example.org/scanner.json",
        },
        parent_id=study.id,
        skip_validation=True,
    )


def test_a_first_push_counts_every_record_it_created() -> None:
    seek = _seek()
    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")

    assert result.created_count == len(_created_on(seek))


def test_a_re_push_counts_what_it_created_beside_a_reused_data_file() -> None:
    second, again, _ = _re_push_adding_an_assay()

    assert _created_on(second) == ["stream", "assay"]
    assert again.created_count == 2


def test_a_re_push_of_an_unchanged_dataset_creates_nothing() -> None:
    c = _dataset()
    first = _seek()
    result = sync_dataset_to_seek(first, c, project_id="1")
    second = _holding_all(first, result)

    again = sync_dataset_to_seek(second, c, project_id="1")

    assert _created_on(second) == []
    assert again.created_count == 0


def test_a_re_push_reaches_its_total() -> None:
    _, _, progress = _re_push_adding_an_assay()

    placed, total = progress[-1]
    assert placed == total
    assert len(progress) == total
