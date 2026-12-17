"""Tests for the MetaboLights study -> metabolights-profile mapper (no network)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from metaseed.metabolights import to_metabolights
from metaseed.metabolights.mapper import build_dataset

FIXTURE = Path(__file__).parent / "fixtures" / "study.json"


def _study() -> dict:
    return json.loads(FIXTURE.read_text())


def _entities(client) -> list[dict]:
    return client.serialize()["entities"]


def _by_type(client, entity_type: str) -> list[dict]:
    return [e for e in _entities(client) if e["_type"] == entity_type]


def test_build_dataset_creates_the_full_hierarchy():
    client = build_dataset(_study())

    counts = Counter(e["_type"] for e in _entities(client))
    assert counts["Investigation"] == 1
    assert counts["Person"] == 2
    assert counts["Publication"] == 1
    assert counts["Study"] == 1
    assert counts["Factor"] == 2
    assert counts["Protocol"] == 2
    assert counts["Sample"] == 1
    assert counts["Assay"] == 1
    assert counts["DataFile"] == 1


def test_investigation_and_study_fields_are_mapped():
    client = build_dataset(_study())

    inv = _by_type(client, "Investigation")[0]
    assert inv["identifier"] == "MTBLS1"
    assert inv["accession"] == "MTBLS1"
    assert inv["title"].startswith("A metabolomic study")
    assert inv["public_release_date"] == "2012-02-14"

    study = _by_type(client, "Study")[0]
    assert study["identifier"] == "MTBLS1"
    assert study["study_design_descriptors"] == [
        "diabetes mellitus",
        "untargeted metabolites",
        "NMR spectroscopy",
    ]


def test_people_publications_factors_and_protocols_are_mapped():
    client = build_dataset(_study())

    people = {p["last_name"]: p for p in _by_type(client, "Person")}
    assert people["Carter"]["email"] == "s.carter@example.org"
    assert people["Carter"]["roles"] == ["principal investigator role"]

    publication = _by_type(client, "Publication")[0]
    assert publication["doi"] == "10.1152/physiolgenomics.90264.2008"
    assert publication["status"] == "Published"

    factors = {f["name"]: f for f in _by_type(client, "Factor")}
    assert factors["Gender"]["factor_type"] == "Gender"

    protocols = {p["name"]: p for p in _by_type(client, "Protocol")}
    assert protocols["NMR spectroscopy"]["protocol_type"] == "NMR spectroscopy"

    # Only named parameters become entities; the empty placeholder is dropped.
    params = {p["name"] for p in _by_type(client, "ProtocolParameter")}
    assert params == {"Instrument", "NMR tube type"}


def test_sample_organism_and_characteristics_are_mapped():
    client = build_dataset(_study())

    sample = _by_type(client, "Sample")[0]
    assert sample["name"] == "ADG10003u_007"
    assert sample["organism"] == "Homo sapiens"
    assert sample["organism_part"] == "urine"
    # organism_term is left unset: resolving it would hit OLS4 (network).
    assert "organism_term" not in sample

    categories = {c["category"] for c in _by_type(client, "Characteristic")}
    assert {"Organism", "Organism part"} <= categories

    factor_value = _by_type(client, "FactorValue")[0]
    assert factor_value["factor_name"] == "Gender"
    assert factor_value["value"] == "Male"


def test_assay_references_raw_files_by_name_not_downloads():
    client = build_dataset(_study())

    assay = _by_type(client, "Assay")[0]
    assert assay["filename"].startswith("a_MTBLS1")
    assert assay["technology_type"] == "NMR spectroscopy"
    assert assay["measurement_type"] == "metabolite profiling"
    assert assay["samples"] == ["ADG10003u_007"]
    assert assay["metabolite_assignment_file"].endswith("_maf.tsv")

    data_file = _by_type(client, "DataFile")[0]
    # The name the a_*.txt file uses, as the ISA-Tab path records it; a URL
    # here was exported into the assay file's data-file column.
    assert data_file["filename"] == "ADG10003u_007.zip"
    assert data_file["file_type"] == "Raw Spectral Data File"


def test_empty_document_yields_empty_dataset():
    assert build_dataset({}).serialize()["entities"] == []
    assert build_dataset({"isaInvestigation": {}}).serialize()["entities"] == []


class TestMafSelectionHonorsTheDeclaredFile:
    """Each assay imports metabolites from ITS OWN declared MAF.

    The MAF was selected by "the sole m_* file": a multi-MAF study (the
    normal MetaboLights layout for multi-assay studies) imported no
    metabolites at all, and a single-MAF multi-assay study attached the same
    metabolites to every assay — even though each assay's exact MAF name was
    parsed from its comments and stored beside the choice being made.
    """

    _MAF = (
        "database_identifier\tchemical_formula\tsmiles\tinchi\t"
        "metabolite_identification\n"
        "CHEBI:{n}\tC6H12O6\t-\t-\tmetabolite-{n}\n"
    )

    def _study_with_two_assays(self) -> dict:
        study = _study()
        assay = json.loads(
            json.dumps(study["isaInvestigation"]["studies"][0]["assays"][0])
        )
        assay["filename"] = "a_second.txt"
        assay["comments"] = [
            {"name": "Metabolite Assignment File", "value": "m_second_maf.tsv"}
        ]
        study["isaInvestigation"]["studies"][0]["assays"].append(assay)
        return study

    def test_two_assays_each_get_their_own_maf(self):
        study = self._study_with_two_assays()
        isatab = {
            "m_MTBLS1_NMR_metabolite_profiling_v2_maf.tsv": self._MAF.format(n=1),
            "m_second_maf.tsv": self._MAF.format(n=2),
        }

        client = build_dataset(study, isatab_files=isatab)

        assays = _by_type(client, "Assay")
        metabolites = _by_type(client, "Metabolite")
        assert metabolites, "a multi-MAF study must import metabolites"
        names = {m.get("metabolite_identification") for m in metabolites}
        assert names == {"metabolite-1", "metabolite-2"}
        assert len(assays) == 2


_ONE_MAF = "database_identifier\tmetabolite_identification\nCHEBI:17234\tglucose\n"
_ONE_ASSAY_FILE = "Sample Name\tRaw Spectral Data File\nS1\tpos-1.mzML\n"


def _assay(filename: str, maf: str | None) -> dict:
    comments = [{"name": "Metabolite Assignment File", "value": maf}] if maf else []
    return {"filename": filename, "comments": comments}


def _study_of(*assays: dict) -> dict:
    return {
        "isaInvestigation": {
            "identifier": "MTBLS0",
            "studies": [{"identifier": "MTBLS0", "assays": list(assays)}],
        }
    }


def _metabolites_by_assay(client) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {
        a["identifier"]: [] for a in _by_type(client, "Assay")
    }
    for metabolite in _by_type(client, "Metabolite"):
        found[metabolite["_parent_unique_id"]].append(
            metabolite["metabolite_identification"]
        )
    return found


def _data_files_by_assay(client) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {
        a["identifier"]: [] for a in _by_type(client, "Assay")
    }
    for data_file in _by_type(client, "DataFile"):
        found[data_file["_parent_unique_id"]].append(data_file["filename"])
    return found


class TestTheStudysOnlyFileIsNotAnotherAssays:
    """The only m_* or a_* file of a study stood in for any assay whose own
    was not named or not held, so in a two-assay study one assay received
    the other's metabolites and data files (#809)."""

    def test_an_assay_naming_no_maf_gets_none_of_another_s(self) -> None:
        study = _study_of(_assay("a_pos.txt", "m_pos.tsv"), _assay("a_neg.txt", None))

        client = build_dataset(study, isatab_files={"m_pos.tsv": _ONE_MAF})

        assert _metabolites_by_assay(client) == {"a_pos": ["glucose"], "a_neg": []}

    def test_an_assay_naming_a_maf_the_study_lacks_gets_none(self) -> None:
        study = _study_of(
            _assay("a_pos.txt", "m_pos.tsv"), _assay("a_neg.txt", "m_neg.tsv")
        )

        client = build_dataset(study, isatab_files={"m_pos.tsv": _ONE_MAF})

        assert _metabolites_by_assay(client) == {"a_pos": ["glucose"], "a_neg": []}

    def test_two_assays_naming_no_maf_share_none(self) -> None:
        study = _study_of(_assay("a_pos.txt", None), _assay("a_neg.txt", None))

        client = build_dataset(study, isatab_files={"m_only.tsv": _ONE_MAF})

        assert _metabolites_by_assay(client) == {"a_pos": [], "a_neg": []}

    def test_an_assay_file_the_study_lacks_is_not_another_s(self) -> None:
        study = _study_of(_assay("a_pos.txt", None), _assay("a_neg.txt", None))

        client = build_dataset(study, isatab_files={"a_pos.txt": _ONE_ASSAY_FILE})

        assert _data_files_by_assay(client) == {"a_pos": ["pos-1.mzML"], "a_neg": []}

    def test_a_single_assay_takes_the_study_s_only_files(self) -> None:
        """One assay: the only file of each kind cannot be another's."""
        study = _study_of(_assay("a_listed.txt", None))
        files = {"a_held.txt": _ONE_ASSAY_FILE, "m_held.tsv": _ONE_MAF}

        client = build_dataset(study, isatab_files=files)

        assert _metabolites_by_assay(client) == {"a_listed": ["glucose"]}
        assert _data_files_by_assay(client) == {"a_listed": ["pos-1.mzML"]}


def test_an_exported_assay_file_names_its_data_files() -> None:
    """The ISA-JSON path stored a download URL as the filename, which the
    exporter then wrote into the a_*.txt data-file column."""
    documents = to_metabolights(build_dataset(_study()))

    (assay_file,) = [text for name, text in documents.items() if name.startswith("a_")]
    assert "ADG10003u_007.zip" in assay_file
    assert "://" not in assay_file
