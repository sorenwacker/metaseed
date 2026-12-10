"""A profile's whole SEEK model as definition files (#521, gaps 1, 2 and 5).

The export wrote the ISA Templates only. The Extended Metadata Types, their
nested types and the vocabularies they use came from a hand-maintained
repository, and a template column lost the name of its vocabulary. See
docs/guides/seek-export.md, *Export the whole model*.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.seek.model_export import (
    ModelExportError,
    entities_without_type,
    model_files,
)

_YES_NO_DEPENDS = ["Yes", "No", "It depends"]


def _field(name: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "type": "string", **extra}


def _spec() -> dict[str, Any]:
    return {
        "name": "test-model",
        "version": "1.3.0",
        "root_entity": "Investigation",
        "seek": {"template_group": "Test"},
        "entities": {
            "Investigation": {
                "fields": [
                    _field("title"),
                    {"name": "studies", "type": "list", "items": "Study"},
                ],
                "seek": {"role": "Investigation"},
            },
            "Study": {
                "fields": [
                    _field("title"),
                    _field("description"),
                    _field("study_id", label="Study id"),
                    _field("site_latitude", label="Latitude"),
                    _field("cultural_practices", seek_attribute_type="Text"),
                    _field(
                        "access_commercial_use",
                        constraints={"enum": _YES_NO_DEPENDS},
                        seek_controlled_vocab="yes_no_depends",
                    ),
                    _field(
                        "access_teaching_use",
                        constraints={"enum": _YES_NO_DEPENDS},
                        seek_controlled_vocab="yes_no_depends",
                    ),
                    {"name": "sources", "type": "list", "items": "Source"},
                    {"name": "assays", "type": "list", "items": "Assay"},
                    {"name": "others", "type": "list", "items": "Other"},
                ],
                "seek": {
                    "role": "Study",
                    "extended_metadata": "Test study 1.3.0",
                    "extended_metadata_groups": {
                        "site": "location_m",
                        "access": "data_access_protocol",
                    },
                },
            },
            "Source": {
                "fields": [_field("Source Name", isa_tag="source", required=True)],
                "seek": {"role": "Sample", "template": "Test source"},
            },
            "Assay": {
                "fields": [
                    _field("title"),
                    _field("assay_class"),
                    _field("platform", constraints={"enum": ["Illumina", "PacBio"]}),
                    {"name": "materials", "type": "list", "items": "Material"},
                ],
                "seek": {"role": "Assay", "extended_metadata": "Test assay 1.3.0"},
            },
            "Material": {
                "fields": [
                    _field("Input", isa_tag="input"),
                    _field("Protocol", isa_tag="protocol"),
                    _field("material_id", isa_tag="other_material", required=True),
                    _field(
                        "file_type",
                        constraints={"enum": ["raw", "processed"]},
                        seek_attribute_type="Controlled Vocabulary",
                        seek_controlled_vocab="test_file_type",
                    ),
                ],
                "seek": {"role": "Sample", "template": "Test material"},
            },
            "Other": {
                "fields": [_field("title"), _field("instrument")],
                "seek": {"role": "Assay"},
            },
        },
    }


def _profile(spec: dict[str, Any] | None = None):
    return MetaseedClient.from_spec(spec or _spec()).facade.profile_spec


def _attributes(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {a["title"]: a for a in document["attributes"]}


def test_the_layout_has_templates_vocabularies_and_types() -> None:
    files = model_files(_profile())

    assert set(files) == {
        "sample_templates/test_source.json",
        "sample_templates/test_material.json",
        "sample_templates/test_model_assay_data_file_1_3_0.json",
        "controlled_vocabularies/vocabularies.json",
        "extended_metadata/test_study_1_3_0.json",
        "extended_metadata/test_assay_1_3_0.json",
        "extended_metadata/nested_location.json",
        "extended_metadata/nested_data_access_protocol.json",
    }


def test_a_study_type_holds_its_own_fields_and_links_its_nested_types() -> None:
    study = model_files(_profile())["extended_metadata/test_study_1_3_0.json"]

    assert (study["title"], study["supported_type"], study["enabled"]) == (
        "Test study 1.3.0",
        "Study",
        True,
    )
    assert [a["title"] for a in study["attributes"]] == [
        "study_id",
        "location_m",
        "cultural_practices",
        "data_access_protocol",
    ]
    attributes = _attributes(study)
    assert attributes["study_id"]["label"] == "Study id"
    assert attributes["location_m"]["type"] == "Linked Extended Metadata"
    assert attributes["data_access_protocol"]["type"] == "Linked Extended Metadata"
    # The SEEK attribute type a field declares wins, as on a template column.
    assert attributes["cultural_practices"]["type"] == "Text"


def test_a_nested_type_takes_the_group_s_fields_without_the_prefix() -> None:
    files = model_files(_profile())

    location = files["extended_metadata/nested_location.json"]
    access = files["extended_metadata/nested_data_access_protocol.json"]
    assert (location["title"], location["supported_type"]) == (
        "location",
        "ExtendedMetadata",
    )
    assert _attributes(location)["latitude"]["label"] == "Latitude"
    assert _attributes(access)["commercial_use"] == {
        "title": "commercial_use",
        "type": "Controlled Vocabulary",
        "cv": "yes_no_depends",
        "required": False,
    }


def test_an_assay_type_leaves_out_seek_s_own_assay_attributes() -> None:
    assay = model_files(_profile())["extended_metadata/test_assay_1_3_0.json"]

    assert assay["supported_type"] == "Assay"
    assert list(_attributes(assay)) == ["platform"]
    assert _attributes(assay)["platform"]["cv"] == "test-model Assay.platform"


def test_the_vocabularies_are_written_once_each_with_their_terms() -> None:
    carrier = model_files(_profile())["controlled_vocabularies/vocabularies.json"]

    template = carrier["data"][0]
    assert template["metadata"]["group"] == "Test-vocabularies-1.3.0"
    columns = {c["name"]: c for c in template["data"]}
    assert set(columns) == {"yes_no_depends", "test-model Assay.platform"}
    assert columns["yes_no_depends"]["CVList"] == _YES_NO_DEPENDS
    assert columns["yes_no_depends"]["dataType"] == "Controlled Vocabulary"


def test_a_template_column_keeps_the_name_of_its_vocabulary() -> None:
    material = model_files(_profile())["sample_templates/test_material.json"]

    column = next(c for c in material["data"][0]["data"] if c["name"] == "file_type")
    assert column["cv"] == "test_file_type"
    assert column["CVList"] == ["raw", "processed"]


def test_two_fields_naming_one_vocabulary_must_agree_on_its_terms() -> None:
    spec = _spec()
    spec["entities"]["Study"]["fields"][6]["constraints"] = {"enum": ["Yes", "No"]}

    with pytest.raises(ModelExportError, match="yes_no_depends"):
        model_files(_profile(spec))


def test_an_entity_with_metadata_but_no_type_is_listed() -> None:
    assert entities_without_type(_profile()) == ["Other"]


def test_the_cli_writes_the_layout(tmp_path: Path, monkeypatch) -> None:
    from metaseed.cli.commands.seek import app

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / "test-model" / "1.3.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(_spec()))
    out = tmp_path / "model"

    result = CliRunner().invoke(
        app, ["model", "-p", "test-model", "-v", "1.3.0", "-o", str(out)]
    )

    assert result.exit_code == 0, result.output
    study = json.loads(
        (out / "extended_metadata" / "test_study_1_3_0.json").read_text()
    )
    assert study["title"] == "Test study 1.3.0"
    assert "Other" in result.output


def test_the_seek_page_offers_the_model_download(tmp_path: Path, monkeypatch) -> None:
    from fastapi.testclient import TestClient

    from metaseed.settings import Settings
    from metaseed.ui.app import create_app
    from metaseed.ui.state import AppState

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / "test-model" / "1.3.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(_spec()))
    app = create_app(AppState(profile="isa", version="1.0"))
    app.state.settings = Settings(tmp_path / "settings.json")
    client = TestClient(app)

    page = client.get("/seek").text
    response = client.get(
        "/seek/model", params={"profile": "test-model", "version": "1.3.0"}
    )

    assert 'data-testid="seek-model-download"' in page
    assert 'id="seek-model-profile"' in page
    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert "extended_metadata/nested_location.json" in archive.namelist()
