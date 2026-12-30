"""A missing ISA Template stops the sync before its first write (#518).

On the test SEEK (261209, empty project) a sync whose Templates were not
installed reported them missing only on reaching the Study, after it had
created the Investigation and a placeholder Sample Type. See
docs/guides/seek-export.md, *Install the ISA Templates*.
"""

from __future__ import annotations

from metaseed.seek.sync import sync_dataset_to_seek

from .test_download_holds_every_template import _RecordingTemplates
from .test_sync import _dataset, _FakeSeek
from .test_template_bound import _dataset as bound_dataset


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


def test_a_push_stopped_before_writing_says_so() -> None:
    # The page read "3 entities were not uploaded. Your SEEK copy is
    # incomplete" for a push that had written nothing (261230).
    result = sync_dataset_to_seek(
        _FakeSeek(installed_templates={}), _dataset(), project_id="1"
    )

    assert result.refused


def test_the_message_names_where_an_administrator_installs_templates() -> None:
    # SEEK 1.18 has no upload under its Templates menu; the page's own
    # instructions name Add default Templates (261230).
    result = sync_dataset_to_seek(
        _FakeSeek(installed_templates={}), _dataset(), project_id="1"
    )

    message = result.errors[0][1]
    assert "Add default Templates" in message
    assert "under Templates" not in message


def test_the_command_line_reports_a_refused_push(monkeypatch) -> None:
    import json
    import types

    from typer.testing import CliRunner

    import metaseed.seek.cli as seek_cli
    from metaseed.cli.app import app

    seek = _FakeSeek(installed_templates={})
    monkeypatch.setattr(seek_cli, "_client", lambda: seek)
    monkeypatch.setattr(
        seek_cli,
        "open_dataset",
        lambda _name: (_dataset(), types.SimpleNamespace(profile="isa", version="1.0")),
    )
    monkeypatch.setattr("metaseed.seek.provision.resolve_cv_ids", lambda *_a, **_k: {})

    result = CliRunner().invoke(app, ["seek", "sync", "test-refused", "--project", "1"])

    assert json.loads(result.stdout)["refused"] is True
