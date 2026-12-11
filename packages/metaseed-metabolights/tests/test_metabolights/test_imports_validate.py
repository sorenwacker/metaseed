"""A public MetaboLights study imports into a dataset that passes its own profile.

Checked against what MetaboLights serves (#558): across 25 public studies the
people sit on the study, never the investigation; publication status and
protocol types come in both capitalisations; technology and measurement types
include "mass spectrometry assay" and "untargeted analysis"; metabolites carry
the placeholder "unknown" for an unidentified compound. Network-free: built on
the recorded MTBLS1 document and ISA-Tab files.
"""

from __future__ import annotations

import json
from pathlib import Path

from metaseed.metabolights.mapper import build_dataset

_HERE = Path(__file__).parent
_ISATAB = _HERE.parents[3] / "tests" / "test_isatab" / "fixtures"


def _document(**study_overrides) -> dict:
    document = json.loads((_HERE / "fixtures" / "study.json").read_text())
    investigation = document["isaInvestigation"]
    study = investigation["studies"][0]
    # MetaboLights' shape: people and publications on the study only.
    study.setdefault("people", investigation.pop("people", []))
    study.setdefault("publications", investigation.pop("publications", []))
    investigation["people"] = []
    investigation["publications"] = []
    study.update(study_overrides)
    return document


def _files() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in _ISATAB.iterdir()}


def _of(client, entity_type: str) -> list[dict]:
    return [e for e in client.serialize()["entities"] if e["_type"] == entity_type]


def test_the_studys_people_are_the_investigations_contacts():
    client = build_dataset(_document())
    people = _of(client, "Person")
    assert len(people) == 2
    assert {p["_parent_field"] for p in people} == {"contacts"}


def test_a_value_in_another_case_takes_the_profiles_spelling():
    document = _document()
    study = document["isaInvestigation"]["studies"][0]
    study["publications"] = [
        {"title": "A paper", "status": {"annotationValue": "published"}}
    ]
    study["protocols"] = [
        {"name": "Extraction", "protocolType": {"annotationValue": "Extraction"}}
    ]
    client = build_dataset(document)
    assert _of(client, "Publication")[0]["status"] == "Published"
    assert _of(client, "Protocol")[0]["protocol_type"] == "extraction"


def test_the_placeholder_unknown_is_not_a_database_identifier():
    files = _files()
    maf = next(n for n in files if n.startswith("m_"))
    header, *rows = files[maf].splitlines()
    column = header.split("\t").index("database_identifier")
    cells = rows[0].split("\t")
    cells[column] = "unknown"
    files[maf] = "\n".join([header, "\t".join(cells), *rows[1:]])
    client = build_dataset(_document(), isatab_files=files)
    assert all(
        m.get("database_identifier") != "unknown" for m in _of(client, "Metabolite")
    )


def test_an_assay_is_identified_by_its_file_name_without_extension():
    client = build_dataset(_document(), isatab_files=_files())
    for assay in _of(client, "Assay"):
        assert assay["identifier"] == assay["filename"].removesuffix(".txt")


def test_an_assay_lists_the_samples_its_file_names():
    from metaseed.isatab import read_rows

    files = _files()
    assay_file = files[next(n for n in files if n.startswith("a_"))]
    named = {r["Sample Name"] for r in read_rows(assay_file) if r.get("Sample Name")}
    document = _document()
    for assay in document["isaInvestigation"]["studies"][0]["assays"]:
        assay["samples"] = []  # what MetaboLights' ISA-JSON serves
    client = build_dataset(document, isatab_files=files)
    assert named
    assert set(_of(client, "Assay")[0]["samples"]) == named


def test_metabolights_own_assay_types_are_allowed():
    document = _document()
    study = document["isaInvestigation"]["studies"][0]
    for assay in study["assays"]:
        assay["technologyType"] = {"annotationValue": "NMR spectroscopy assay"}
        assay["measurementType"] = {"annotationValue": "untargeted analysis"}
    client = build_dataset(document, isatab_files=_files())
    fields = {(i.field, str(i.message)[:40]) for i in client.validate().issues}
    assert not {f for f in fields if f[0] in ("technology_type", "measurement_type")}, (
        fields
    )


def test_an_assay_renamed_by_the_web_service_is_read_from_its_real_file():
    # MetaboLights' ISA-JSON names MTBLS366's assay a_MTBLS366_MS_en480_POS_...,
    # while the study's files and its i_Investigation.txt call it
    # a_MTBLS366_en480_POS_...; read by the JSON name, the assay lost its
    # samples, data files and metabolites.
    files = _files()
    real = next(n for n in files if n.startswith("a_"))
    files["i_Investigation.txt"] = f"STUDY ASSAYS\nStudy Assay File Name\t{real}\n"
    document = _document()
    assay = document["isaInvestigation"]["studies"][0]["assays"][0]
    assay["filename"] = "a_renamed_by_the_web_service.txt"
    assay["samples"] = []
    client = build_dataset(document, isatab_files=files)
    imported = _of(client, "Assay")[0]
    assert imported["filename"] == real
    assert imported["samples"]
    assert _of(client, "DataFile")


def _with_maf_cell(column: str, value: str) -> dict[str, str]:
    files = _files()
    maf = next(n for n in files if n.startswith("m_"))
    header, *rows = files[maf].splitlines()
    columns = header.split("\t")
    if column not in columns:  # the recorded MTBLS1 MAF is NMR: no LC-MS columns
        columns.append(column)
        rows = [row + "\t" for row in rows]
    index = columns.index(column)
    cells = rows[0].split("\t")
    cells += [""] * (len(columns) - len(cells))
    cells[index] = value
    files[maf] = "\n".join(["\t".join(columns), "\t".join(cells), *rows[1:]])
    return files


def test_a_decimal_comma_is_read_as_the_number_it_writes():
    # MTBLS581 writes retention times as 0,468433333.
    client = build_dataset(
        _document(), isatab_files=_with_maf_cell("retention_time", "0,468433333")
    )
    times = [m.get("retention_time") for m in _of(client, "Metabolite")]
    assert 0.468433333 in times or "0.468433333" in times, times


def test_a_dash_is_a_placeholder_not_a_value():
    # MTBLS13665 fills 1638 retention times with "-".
    client = build_dataset(
        _document(), isatab_files=_with_maf_cell("retention_time", "-")
    )
    assert all(m.get("retention_time") != "-" for m in _of(client, "Metabolite"))


def test_an_investigation_without_a_title_is_valid():
    # MTBLS533's investigation has an empty title; its study carries one.
    document = _document()
    document["isaInvestigation"]["title"] = ""
    issues = build_dataset(document, isatab_files=_files()).validate().issues
    assert not [i for i in issues if i.field == "title"], issues


def test_a_doi_with_its_scheme_prefix_is_the_doi():
    # MTBLS419 writes doi:10.3390/ijms18020359.
    document = _document()
    document["isaInvestigation"]["studies"][0]["publications"] = [
        {"title": "A paper", "doi": "doi:10.3390/ijms18020359"}
    ]
    assert (
        _of(build_dataset(document), "Publication")[0]["doi"] == "10.3390/ijms18020359"
    )


def test_an_accepted_publication_is_valid():
    # MTBLS614's publication status is "Accepted".
    document = _document()
    document["isaInvestigation"]["studies"][0]["publications"] = [
        {"title": "A paper", "status": {"annotationValue": "Accepted"}}
    ]
    issues = build_dataset(document).validate().issues
    assert not [i for i in issues if i.field == "status"], issues
