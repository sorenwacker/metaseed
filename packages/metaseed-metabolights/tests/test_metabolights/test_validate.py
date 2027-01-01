"""Tests for metabolights CV-term compliance.

The collection logic is checked directly (pure, no network); end-to-end
resolution runs against live OLS4 under ``@pytest.mark.network``. Note that
building a Sample with an ``organism_term`` accession resolves it against OLS4 at
creation time (facade.helper), so the end-to-end test is network-marked for that
reason too.
"""

from __future__ import annotations

import pytest
from tests.live_ols import answered

from metaseed import MetaseedClient
from metaseed.metabolights import validate_cv
from metaseed.metabolights.validate import _cv_terms

# --- CV term collection (pure; no network) ---------------------------------


def test_cv_terms_collects_organism_and_metabolite_accessions():
    entities = [
        {"_type": "Sample", "organism_term": "NCBITaxon:9606"},
        {
            "_type": "Assay",
            "metabolites": [
                {
                    "metabolite_identification": "g",
                    "database_identifier": "CHEBI:17234",
                },
                {
                    "metabolite_identification": "x",
                    "database_identifier": "CHEBI:0000000",
                },
            ],
        },
    ]
    collected = dict(_cv_terms(entities))
    assert collected["Sample[0].organism_term"] == "NCBITaxon:9606"
    assert collected["Assay[0].metabolites[0].database_identifier"] == "CHEBI:17234"
    assert collected["Assay[0].metabolites[1].database_identifier"] == "CHEBI:0000000"


def test_only_chebi_identifiers_are_looked_up_one_by_one():
    """OLS4 holds ChEBI, not HMDB or LIPID MAPS; a cell may hold several (#561)."""
    entities = [
        {
            "_type": "Assay",
            "metabolites": [
                {"database_identifier": "CHEBI:17234|HMDB0000122"},
                {"database_identifier": "HMDB0001844;LMFA01010001"},
                {"database_identifier": "CHEBI:15377; CHEBI:16236"},
            ],
        },
    ]

    collected = _cv_terms(entities)

    assert collected == [
        ("Assay[0].metabolites[0].database_identifier", "CHEBI:17234"),
        ("Assay[0].metabolites[2].database_identifier", "CHEBI:15377"),
        ("Assay[0].metabolites[2].database_identifier", "CHEBI:16236"),
    ]


def test_cv_terms_folds_child_node_metabolites():
    """Metabolites attached as child nodes (imported from a MAF) are collected.

    The importer creates Metabolites as child entities, not inline on the Assay,
    so without the child reconstruction their database_identifier CV terms were
    silently never checked on the real import path.
    """
    from metaseed.metabolights.export import _metabolite_children_by_assay

    client = MetaseedClient("metabolights", "1.0")
    inv = client.create_entity(
        "Investigation",
        {"identifier": "I", "title": "t", "description": "d"},
        skip_validation=True,
    )
    study = client.create_entity(
        "Study",
        {"identifier": "s", "title": "t"},
        parent_id=inv.id,
        skip_validation=True,
    )
    assay = client.create_entity(
        "Assay",
        {
            "identifier": "a",
            "filename": "a_a.txt",
            "technology_type": "mass spectrometry",
            "measurement_type": "metabolite profiling",
        },
        parent_id=study.id,
        skip_validation=True,
    )
    client.create_entity(
        "Metabolite",
        {"metabolite_identification": "g", "database_identifier": "CHEBI:0000000"},
        parent_id=assay.id,
        skip_validation=True,
    )

    entities = client.serialize()["entities"]
    children = _metabolite_children_by_assay(client)
    collected = dict(_cv_terms(entities, children))
    assert "CHEBI:0000000" in collected.values()


# --- CV resolution against live OLS4 ---------------------------------------


def _client(*, organism_term=None, metabolites=None) -> MetaseedClient:
    client = MetaseedClient("metabolights", "1.0")
    inv = client.create_entity(
        "Investigation",
        {"identifier": "I", "title": "t", "description": "d"},
        skip_validation=True,
    )
    study = client.create_entity(
        "Study",
        {"identifier": "s", "title": "t", "description": "d"},
        parent_id=inv.id,
        skip_validation=True,
    )
    client.create_entity(
        "Sample",
        {"name": "S1", "organism": "h", "organism_term": organism_term},
        parent_id=study.id,
        skip_validation=True,
    )
    client.create_entity(
        "Assay",
        {
            "identifier": "a",
            "filename": "a_1.txt",
            "technology_type": "mass spectrometry",
            "measurement_type": "metabolite profiling",
            "samples": ["S1"],
            "metabolites": metabolites or [],
        },
        parent_id=study.id,
        skip_validation=True,
    )
    return client


@pytest.mark.network
def test_valid_cv_terms_resolve():
    client = _client(
        organism_term="NCBITaxon:9606",
        metabolites=[
            {"metabolite_identification": "g", "database_identifier": "CHEBI:17234"}
        ],
    )
    assert answered(validate_cv(client)) == []


@pytest.mark.network
def test_unknown_organism_and_metabolite_terms_are_reported():
    client = _client(
        organism_term="NCBITaxon:9606",
        metabolites=[
            {"metabolite_identification": "x", "database_identifier": "CHEBI:0000000"}
        ],
    )
    errors = answered(validate_cv(client))
    assert [e.field for e in errors] == ["Assay[0].metabolites[0].database_identifier"]
    assert errors[0].rule == "cv_compliance"
