"""A Template column's vocabulary is the one titled like the column (#521, gap 5).

SEEK's *Add default Templates* (``lib/seek/isa_templates/template_extractor.rb``)
reuses the instance vocabulary titled like the column, whatever terms it holds,
and creates one from the column's ``CVList`` only when none exists; the file
has no field that names another vocabulary. CropXR 2.0.0 has two ``file_type``
columns with different terms, so the second one installed took the first one's
terms. See docs/guides/seek-export.md, *ISA Templates*.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.cli import app
from metaseed.seek.preview import build_model_preview
from metaseed.seek.sync import sync_dataset_to_seek
from metaseed.seek.template_rules import (
    instance_vocabulary_mismatches,
    seek_template_warnings,
    vocabulary_clashes,
)

from .test_model_export import _Seek
from .test_sync import _FakeSeek
from .test_template_bound import _SPEC

_SEQUENCING = ["fastq", "bam", "vcf"]
_METABOLOMICS = ["mzML", "raw", "mzTab"]


def _with_file_types(material: list[str], data_file: list[str]) -> dict[str, Any]:
    """The template-bound spec with a ``file_type`` column on two templates."""
    spec = copy.deepcopy(_SPEC)
    spec["name"] = "test-seek-vocab-clash"
    entities = spec["entities"]
    for entity, terms in (("Material", material), ("File", data_file)):
        entities[entity]["fields"].append(
            {
                "name": "file_type",
                "type": "string",
                "isa_tag": "data_file_comment"
                if entity == "File"
                else "other_material_characteristic",
                "constraints": {"enum": terms},
            }
        )
    return spec


def _clashing() -> dict[str, Any]:
    return _with_file_types(_SEQUENCING, _METABOLOMICS)


def _profile(spec: dict[str, Any]):
    return MetaseedClient.from_spec(spec).facade.profile_spec


def _install(tmp_path: Path, monkeypatch, spec: dict[str, Any]) -> str:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / spec["name"] / spec["version"]
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(spec))
    return spec["name"]


def _web(tmp_path: Path, seek: Any = None, monkeypatch=None):
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.settings import Settings
    from metaseed.ui.app import create_app

    if seek is not None:
        monkeypatch.setattr("metaseed.seek.client_from_settings", lambda _c: seek)
    web = create_app(AppState(profile="isa", version="1.0"))
    web.state.settings = Settings(tmp_path / "settings.json")
    web.state.settings.set_adapter_config(
        "seek", {"url": "http://seek.test", "api_key": "k"}
    )
    return TestClient(web)


# ---- columns of one name with different terms, in the profile ----


def test_two_columns_of_one_name_with_different_terms_are_named() -> None:
    (clash,) = vocabulary_clashes(_profile(_clashing()))

    assert clash.column == "file_type"
    assert {entity for entity, _ in clash.columns} == {"Material", "File"}
    assert "Material" in str(clash) and "File" in str(clash)


def test_columns_of_one_name_with_the_same_terms_in_another_order_share_one() -> None:
    spec = _with_file_types(_SEQUENCING, list(reversed(_SEQUENCING)))

    assert vocabulary_clashes(_profile(spec)) == []


def test_the_isa_templates_command_writes_nothing_for_a_clash(
    tmp_path: Path, monkeypatch
) -> None:
    name = _install(tmp_path, monkeypatch, _clashing())
    output = tmp_path / "templates.json"

    result = CliRunner().invoke(
        app, ["seek", "isa-templates", "-p", name, "-v", "1.0", "-o", str(output)]
    )

    assert result.exit_code != 0
    assert "file_type" in result.output
    assert not output.exists()


def test_the_templates_download_is_refused_for_a_clash(
    tmp_path: Path, monkeypatch
) -> None:
    name = _install(tmp_path, monkeypatch, _clashing())

    response = _web(tmp_path).get(
        "/seek/isa-templates", params={"profile": name, "version": "1.0"}
    )

    assert response.status_code == 409
    assert "file_type" in response.text
    assert "attachment" not in response.headers.get("content-disposition", "")


def test_the_seek_page_names_the_clash(tmp_path: Path, monkeypatch) -> None:
    name = _install(tmp_path, monkeypatch, _clashing())

    response = _web(tmp_path).get(
        "/seek/preview", params={"profile": name, "version": "1.0"}
    )

    assert response.status_code == 200
    assert 'data-testid="seek-template-vocabulary-clashes"' in response.text
    assert "file_type" in response.text


def test_the_model_preview_carries_the_clash() -> None:
    preview = build_model_preview(_profile(_clashing()))

    assert any("file_type" in line for line in preview.vocabulary_clashes)


def test_spec_validate_warns_of_the_clash() -> None:
    warnings = seek_template_warnings(_profile(_clashing()))

    assert any("file_type" in w and "vocabulary" in w for w in warnings), warnings


def test_the_sync_is_not_stopped_by_a_clash() -> None:
    # An instance installed through the API can link each column to its own
    # vocabulary; only the uploaded file cannot, so the sync goes on.
    client = MetaseedClient.from_spec(_clashing())
    client.create_entity(
        "Investigation", {"identifier": "I1", "title": "inv"}, skip_validation=True
    )

    result = sync_dataset_to_seek(_FakeSeek(), client, project_id="1")

    assert not any("file_type" in message for _, message in result.errors)


# ---- a vocabulary of the column's title already on the instance ----


def _one_file_type(terms: list[str]) -> dict[str, Any]:
    spec = copy.deepcopy(_SPEC)
    spec["name"] = "test-seek-vocab-instance"
    spec["entities"]["File"]["fields"].append(
        {
            "name": "file_type",
            "type": "string",
            "isa_tag": "data_file_comment",
            "constraints": {"enum": terms},
        }
    )
    return spec


def test_a_column_whose_title_names_an_instance_vocabulary_with_other_terms() -> None:
    seek = _Seek(vocabularies=[{"id": "7", "title": "file_type", "terms": _SEQUENCING}])

    (mismatch,) = instance_vocabulary_mismatches(
        _profile(_one_file_type(_METABOLOMICS)), seek
    )

    assert mismatch.column == "file_type"
    assert mismatch.vocabulary_id == "7"
    assert list(mismatch.instance_terms) == _SEQUENCING
    assert list(mismatch.profile_terms) == _METABOLOMICS
    assert mismatch.entities == ("File",)


def test_every_column_of_the_title_is_compared_not_only_the_first() -> None:
    # cropxr-combined 2.0.0 on a SEEK holding the sequencing file_type: the
    # sequencing column matches, the metabolomics column would get its terms.
    seek = _Seek(vocabularies=[{"id": "7", "title": "file_type", "terms": _SEQUENCING}])

    (mismatch,) = instance_vocabulary_mismatches(_profile(_clashing()), seek)

    assert mismatch.entities == ("File",)
    assert list(mismatch.profile_terms) == _METABOLOMICS


def test_the_vocabulary_seek_takes_is_the_first_of_the_title() -> None:
    # find_by(title:) takes the first; a newer one with the right terms is not used.
    seek = _Seek(
        vocabularies=[
            {"id": "9", "title": "file_type", "terms": _METABOLOMICS},
            {"id": "7", "title": "file_type", "terms": _SEQUENCING},
        ]
    )

    (mismatch,) = instance_vocabulary_mismatches(
        _profile(_one_file_type(_METABOLOMICS)), seek
    )

    assert mismatch.vocabulary_id == "7"


def test_a_column_whose_instance_vocabulary_holds_its_terms_is_not_named() -> None:
    seek = _Seek(
        vocabularies=[
            {"id": "7", "title": "file_type", "terms": list(reversed(_METABOLOMICS))}
        ]
    )

    assert (
        instance_vocabulary_mismatches(_profile(_one_file_type(_METABOLOMICS)), seek)
        == []
    )


def test_a_column_with_no_vocabulary_of_its_title_is_not_named() -> None:
    assert (
        instance_vocabulary_mismatches(_profile(_one_file_type(_METABOLOMICS)), _Seek())
        == []
    )


def test_the_seek_page_lists_the_columns_seek_would_install_with_other_terms(
    tmp_path: Path, monkeypatch
) -> None:
    name = _install(tmp_path, monkeypatch, _one_file_type(_METABOLOMICS))
    seek = _Seek(vocabularies=[{"id": "7", "title": "file_type", "terms": _SEQUENCING}])

    response = _web(tmp_path, seek, monkeypatch).get(
        "/seek/isa-templates/check", params={"profile": name, "version": "1.0"}
    )

    assert response.status_code == 200
    assert 'data-testid="seek-template-vocabulary-mismatch"' in response.text
    assert "file_type" in response.text and "id 7" in response.text
    assert "bam" in response.text and "mzTab" in response.text


def test_the_seek_page_says_when_every_column_gets_its_terms(
    tmp_path: Path, monkeypatch
) -> None:
    name = _install(tmp_path, monkeypatch, _one_file_type(_METABOLOMICS))

    response = _web(tmp_path, _Seek(), monkeypatch).get(
        "/seek/isa-templates/check", params={"profile": name, "version": "1.0"}
    )

    assert response.status_code == 200
    assert 'data-testid="seek-template-vocabulary-ok"' in response.text


def test_the_seek_page_offers_the_check_beside_the_download(tmp_path: Path) -> None:
    response = _web(tmp_path).get("/seek")

    assert 'data-testid="seek-template-vocabulary-check"' in response.text


def test_the_check_does_not_call_a_clashing_profile_fine_on_an_empty_seek(
    tmp_path: Path, monkeypatch
) -> None:
    # No vocabulary of the title yet: SEEK creates one from the first column's
    # terms and gives it to the second column too, so "every column gets its
    # own terms" would be false.
    name = _install(tmp_path, monkeypatch, _clashing())

    response = _web(tmp_path, _Seek(), monkeypatch).get(
        "/seek/isa-templates/check", params={"profile": name, "version": "1.0"}
    )

    assert response.status_code == 200
    assert 'data-testid="seek-template-vocabulary-ok"' not in response.text
    assert 'data-testid="seek-template-vocabulary-check-clashes"' in response.text
    assert "mzTab" in response.text
