"""A profile's ISA Templates are checked against SEEK's rules before SEEK sees them (#496).

``cropxr-data-analysis`` 0.4 failed twice on a local SEEK, both times after the
upload: an input column whose title lacked "input" broke *Populate Templates*,
and a study sample level without a protocol column made SEEK reject the Study.
See docs/guides/seek-ready-profiles.md, *SEEK's rules for ISA Templates*.
"""

from __future__ import annotations

import copy
from typing import Any

import pytest
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.cli import app
from metaseed.seek.preview import build_model_preview
from metaseed.seek.sync import sync_dataset_to_seek
from metaseed.seek.template_rules import seek_template_warnings, template_problems
from metaseed.specs.loader import SpecLoader

from .test_sync import _FakeSeek
from .test_template_bound import _SPEC


def _defective() -> dict[str, Any]:
    """The two defects of cropxr-data-analysis 0.4 in the template-bound shape."""
    spec = copy.deepcopy(_SPEC)
    spec["name"] = "test-seek-defective"
    unit = spec["entities"]["Unit"]["fields"]
    # The input column is named after what it holds, without "input".
    unit[0] = {"name": "datasets", "type": "string", "isa_tag": "input"}
    # The study sample level has no protocol column.
    spec["entities"]["Unit"]["fields"] = [
        f for f in unit if f.get("isa_tag") != "protocol"
    ]
    return spec


def _profile(spec: dict[str, Any]):
    return MetaseedClient.from_spec(spec).facade.profile_spec


def test_a_sound_template_bound_profile_has_no_problems() -> None:
    assert template_problems(_profile(_SPEC)) == []


def test_an_input_without_input_in_its_title_is_named() -> None:
    problems = template_problems(_profile(_defective()))

    (problem,) = [p for p in problems if p.field == "datasets"]
    assert problem.entity == "Unit"
    assert "input" in problem.rule and "title" in problem.rule


def test_a_study_sample_level_without_a_protocol_is_named() -> None:
    problems = template_problems(_profile(_defective()))

    assert any(
        p.entity == "Unit" and p.field is None and "'protocol'" in p.rule
        for p in problems
    ), [str(p) for p in problems]


@pytest.mark.parametrize(
    ("profile", "version"),
    [
        (name, version)
        for name in ("seek-ready-template",)
        for version in SpecLoader().list_versions(name)
    ],
)
def test_every_shipped_seek_profile_meets_seeks_rules(
    profile: str, version: str
) -> None:
    spec = SpecLoader().load_profile(version, profile)

    assert [str(p) for p in template_problems(spec)] == []


def test_the_model_preview_lists_the_problems() -> None:
    preview = build_model_preview(_profile(_defective()))

    assert any("datasets" in p for p in preview.template_problems)


def test_spec_validate_warns_and_still_calls_the_draft_valid() -> None:
    from metaseed.specs.builder import SpecBuilder

    builder = SpecBuilder.from_spec(_profile(_defective()))

    assert builder.validate() == []
    assert any("Unit.datasets" in w and "'input'" in w for w in builder.warnings())


def test_the_isa_templates_command_writes_nothing_for_such_a_profile(
    tmp_path, monkeypatch
) -> None:
    import yaml

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / "test-seek-defective" / "1.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(_defective()))
    output = tmp_path / "templates.json"

    result = CliRunner().invoke(
        app,
        [
            "seek",
            "isa-templates",
            "-p",
            "test-seek-defective",
            "-v",
            "1.0",
            "-o",
            str(output),
        ],
    )

    assert result.exit_code != 0
    assert "datasets" in result.output
    assert not output.exists()


def test_the_sync_stops_before_writing() -> None:
    client = MetaseedClient.from_spec(_defective())
    client.create_entity(
        "Investigation", {"identifier": "I1", "title": "inv"}, skip_validation=True
    )
    seek = _FakeSeek()

    result = sync_dataset_to_seek(seek, client, project_id="1")

    assert seek.calls == [], "the push wrote to SEEK"
    assert any("datasets" in message for _, message in result.errors)


@pytest.fixture
def defective_installed(tmp_path, monkeypatch) -> str:
    """The defective profile in a private user specs directory."""
    import yaml

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / "test-seek-defective" / "1.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(_defective()))
    return "test-seek-defective"


def _web_client(tmp_path):
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.settings import Settings
    from metaseed.ui.app import create_app

    app = create_app(AppState(profile="isa", version="1.0"))
    app.state.settings = Settings(tmp_path / "settings.json")
    return TestClient(app)


def test_the_seek_page_lists_the_problems(tmp_path, defective_installed) -> None:
    response = _web_client(tmp_path).get(
        "/seek/preview", params={"profile": defective_installed, "version": "1.0"}
    )

    assert response.status_code == 200
    assert 'data-testid="seek-template-problems"' in response.text
    assert "Unit.datasets" in response.text


def test_the_templates_download_is_refused(tmp_path, defective_installed) -> None:
    response = _web_client(tmp_path).get(
        "/seek/isa-templates", params={"profile": defective_installed, "version": "1.0"}
    )

    assert response.status_code == 409
    assert "Unit.datasets" in response.text
    assert "attachment" not in response.headers.get("content-disposition", "")


def _versioned_titles(spec: dict[str, Any]) -> dict[str, Any]:
    """The spec with every profile-named template title ending in its version."""
    spec = copy.deepcopy(spec)
    for entity in spec["entities"].values():
        seek = entity.get("seek") or {}
        if seek.get("template"):
            seek["template"] = f"{seek['template']} ({spec['version']})"
    return spec


def test_a_template_title_without_the_profile_version_is_warned() -> None:
    warnings = seek_template_warnings(_profile(_SPEC))

    assert any(
        "'CropXR source'" in w and "version" in w and "1.0" in w for w in warnings
    ), warnings


def test_a_template_title_with_the_profile_version_is_not_warned() -> None:
    warnings = seek_template_warnings(_profile(_versioned_titles(_SPEC)))

    assert not [w for w in warnings if "version" in w], warnings
