"""A public PRIDE project imports into a dataset that passes the pride profile.

Checked against what PRIDE serves (#559): species come as NEWT terms the
importer stores as NCBITaxon terms; file categories include "EXPERIMENTAL
DESIGN" (PRIDE:0000584) and "IMAGE DATA" (PRIDE:0000467, MS image files);
checksums are SHA-1; "PRIDE:0000398" lists no modification; a protocol PRIDE
does not have is "Not available". Network-free, on the recorded PXD000001.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from metaseed.pride.mapper import build_dataset

FIXTURES = Path(__file__).parent / "fixtures"


def _project() -> dict:
    return json.loads((FIXTURES / "project.json").read_text())


def _files() -> list[dict]:
    return json.loads((FIXTURES / "files.json").read_text())


def _of(client, entity_type: str) -> list[dict]:
    return [e for e in client.serialize()["entities"] if e["_type"] == entity_type]


def _fields_with_issues(client) -> set[str]:
    return {i.field for i in client.validate().issues}


@pytest.mark.parametrize("version", ["1.0", "2.0"])
def test_a_species_term_passes_the_taxonomy_rule(version):
    client = build_dataset(_project(), _files(), version=version)
    assert any(s.get("ncbi_taxonomy_id") for s in _of(client, "Species"))
    assert "ncbi_taxonomy_id" not in _fields_with_issues(client)


@pytest.mark.parametrize(
    ("served", "stored"),
    [("EXPERIMENTAL DESIGN", "EXPERIMENTAL_DESIGN"), ("IMAGE DATA", "MS_IMAGE_DATA")],
)
def test_a_file_category_takes_the_submission_name(served, stored):
    files = _files()
    files[0]["fileCategory"] = {"value": served}
    client = build_dataset(_project(), files)
    assert stored in {f.get("file_type") for f in _of(client, "DataFile")}
    assert "file_type" not in _fields_with_issues(client)


def test_a_sha1_checksum_is_valid():
    files = _files()
    files[0]["checksum"] = "328fe37b2d9cc66b5370afeda09376a1b2c3d4e5"
    client = build_dataset(_project(), files)
    assert "checksum" not in _fields_with_issues(client)


def test_the_no_modification_term_is_not_a_modification():
    project = _project()
    project["identifiedPTMStrings"] = [
        {"accession": "PRIDE:0000398", "name": "No PTMs are included in the dataset"}
    ]
    assert _of(build_dataset(project, _files()), "Modification") == []


def test_not_available_is_not_a_protocol():
    project = _project()
    project["sampleProcessingProtocol"] = "Not available"
    dataset = _of(build_dataset(project, _files()), "Dataset")[0]
    assert dataset.get("sample_processing_protocol") in (None, "")
