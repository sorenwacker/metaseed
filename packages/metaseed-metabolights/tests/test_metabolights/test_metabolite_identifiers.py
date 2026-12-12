"""Which metabolite identifiers the metabolights profile accepts (#561).

MetaboLights' MAFs identify compounds in ChEBI, HMDB and LIPID MAPS, several to a
cell, and mostly leave the ``database`` column empty. The profile checked for
ChEBI alone, so real studies failed on correct identifiers.
"""

from __future__ import annotations

import pytest

from metaseed import MetaseedClient


def _issues(identifier: str) -> list[str]:
    client = MetaseedClient("metabolights", "1.0")
    metabolite = client.create_entity(
        "Metabolite",
        {"metabolite_identification": "glucose", "database_identifier": identifier},
        skip_validation=True,
    )
    return [
        issue.message
        for issue in client.validate_entity(metabolite.id).issues
        if issue.field == "database_identifier"
    ]


@pytest.mark.parametrize(
    "identifier",
    [
        "CHEBI:17234",
        "HMDB0001844",
        "HMDB01844",
        "LMFA01010001",
        "LMSP0501AB02",
        "HMDB0001844;LMFA01010001",
        "CHEBI:17234|HMDB0000122",
        "HMDB0001844; HMDB0000122",
    ],
)
def test_identifiers_from_chebi_hmdb_and_lipid_maps_pass(identifier: str) -> None:
    assert _issues(identifier) == []


@pytest.mark.parametrize(
    "identifier",
    [
        "HMDB",  # a database name with no identifier
        "mws0123",  # a laboratory or vendor code
        "pmb0456",
        "123.45_6.78min",  # a mass and retention-time code
        "C00031",  # KEGG: its form does not name the database
        "5793",  # METLIN or PubChem: a bare number
        "HMDB0001844;",  # an empty part
        "CHEBI:17234;mws0123",  # one part names no database
    ],
)
def test_values_that_name_no_database_fail(identifier: str) -> None:
    assert _issues(identifier)


def test_the_maf_database_columns_are_fields() -> None:
    client = MetaseedClient("metabolights", "1.0")
    metabolite = client.create_entity(
        "Metabolite",
        {
            "metabolite_identification": "glucose",
            "database_identifier": "HMDB0000122",
            "database": "HMDB",
            "database_version": "5.0",
        },
    )

    data = client.get_entity_data(metabolite.id)

    assert (data["database"], data["database_version"]) == ("HMDB", "5.0")
