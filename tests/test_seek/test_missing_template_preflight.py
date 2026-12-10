"""A missing ISA Template stops the sync before its first write (#518).

On the test SEEK (261209, empty project) a sync whose Templates were not
installed reported them missing only on reaching the Study, after it had
created the Investigation and a placeholder Sample Type. See
docs/guides/seek-export.md, *Install the ISA Templates*.
"""

from __future__ import annotations

from tests.test_seek.test_download_holds_every_template import _RecordingTemplates
from tests.test_seek.test_sync import _dataset, _FakeSeek
from tests.test_seek.test_template_bound import _dataset as bound_dataset

from metaseed.seek.sync import sync_dataset_to_seek


def _missing(result) -> set[str]:
    return {
        message.split("'")[1]
        for key, message in result.errors
        if key.startswith("template:")
    }


def test_nothing_is_written_when_templates_are_missing() -> None:
    seek = _FakeSeek(installed_templates={})

    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")

    assert result.errors
    assert seek.calls == [], [kind for kind, _ in seek.calls]


def test_every_missing_template_is_named_at_once() -> None:
    # Everything the sync would look up, read from a run with all installed.
    recording = _RecordingTemplates()
    sync_dataset_to_seek(
        _FakeSeek(installed_templates=recording), _dataset(), project_id="1"
    )
    # The versioned titles; the unversioned fallback is asked only when absent.
    needed = {title for title in recording.asked if "(" in title}
    seek = _FakeSeek(installed_templates={})

    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")

    assert _missing(result) == needed, result.errors


def test_a_template_bound_dataset_names_its_missing_templates_before_writing() -> None:
    seek = _FakeSeek(installed_templates={"CropXR source": ["1"]})

    result = sync_dataset_to_seek(seek, bound_dataset(), project_id="1")

    assert seek.calls == []
    assert _missing(result) == {
        "CropXR phenotyping observation unit",
        "CropXR phenotyping assay",
        "CropXR phenotyping data file",
    }, result.errors


def test_installed_templates_let_the_sync_through() -> None:
    seek = _FakeSeek()

    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")

    assert not result.errors, result.errors
    assert seek.calls
