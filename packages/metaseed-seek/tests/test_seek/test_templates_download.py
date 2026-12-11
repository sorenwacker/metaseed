"""The ISA Templates download says its version and what each Template is for (#531).

Every version downloaded as ``<profile>-isa-templates.json``, so two versions
overwrote each other in a Downloads folder; and the file held a generated
assay Template the page's list of Sample Types never named.
"""

from __future__ import annotations

import copy

import pytest
import yaml

from .test_template_bound import _SPEC, _with_an_assay_declaring_no_template
from .test_template_rules import _web_client


def _install(tmp_path, monkeypatch, spec: dict) -> str:
    spec = copy.deepcopy(spec)
    spec["name"] = "test-seek-download"
    spec["version"] = "2.1.0"
    for entity in spec["entities"].values():
        seek = entity.get("seek") or {}
        if seek.get("template"):
            seek["template"] = f"{seek['template']} (2.1.0)"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / "test-seek-download" / "2.1.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(spec))
    return "test-seek-download"


@pytest.fixture
def installed(tmp_path, monkeypatch) -> str:
    return _install(tmp_path, monkeypatch, _SPEC)


@pytest.fixture
def installed_with_a_bare_assay(tmp_path, monkeypatch) -> str:
    """An Assay entity declaring no template, which needs the generated one."""
    return _install(tmp_path, monkeypatch, _with_an_assay_declaring_no_template())


def test_the_file_name_carries_the_version(tmp_path, installed) -> None:
    response = _web_client(tmp_path).get(
        "/seek/isa-templates", params={"profile": installed, "version": "2.1.0"}
    )

    assert response.status_code == 200, response.text
    disposition = response.headers["content-disposition"]
    assert 'filename="test-seek-download-isa-templates_2_1_0.json"' in disposition


def test_the_page_names_the_generated_assay_template(
    tmp_path, installed_with_a_bare_assay
) -> None:
    installed = installed_with_a_bare_assay
    preview = (
        _web_client(tmp_path)
        .get("/seek/preview", params={"profile": installed, "version": "2.1.0"})
        .text
    )
    templates = (
        _web_client(tmp_path)
        .get("/seek/isa-templates", params={"profile": installed, "version": "2.1.0"})
        .json()
    )

    generated = "test-seek-download assay - data file (2.1.0)"
    titles = [t["metadata"]["name"] for t in templates["data"]]
    assert generated in titles
    note = " ".join(
        preview.split('data-testid="seek-preview-generated-template"')[1][:600].split()
    )
    assert generated in note
    assert "declares no" in note


def test_the_page_names_no_generated_template_when_none_is_needed(
    tmp_path, installed
) -> None:
    preview = (
        _web_client(tmp_path)
        .get("/seek/preview", params={"profile": installed, "version": "2.1.0"})
        .text
    )
    assert 'data-testid="seek-preview-generated-template"' not in preview
