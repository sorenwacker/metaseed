"""A source accession becomes its repository landing page (#580).

DCAT-AP requires ``dct:source`` to be an IRI; see docs/architecture/dcat.md,
*Which way the derivation runs*.
"""

from __future__ import annotations

from typing import Any

import pytest

from metaseed.dcat import build_dcat_dataset
from metaseed.specs.schema import FieldSpec, FieldType


def _source(value: Any) -> list[str]:
    field = FieldSpec(name="accession", type=FieldType.STRING, dcat="dct:source")
    return build_dcat_dataset(
        root_fields=[field], root_entity={"accession": value}
    ).source


@pytest.mark.parametrize(
    ("accession", "iri"),
    [
        ("PXD012345", "https://www.ebi.ac.uk/pride/archive/projects/PXD012345"),
        ("MTBLS1234", "https://www.ebi.ac.uk/metabolights/MTBLS1234"),
        ("PRJEB1234", "https://www.ebi.ac.uk/ena/browser/view/PRJEB1234"),
        ("PRJNA10719", "https://www.ebi.ac.uk/ena/browser/view/PRJNA10719"),
        ("ERP001234", "https://www.ebi.ac.uk/ena/browser/view/ERP001234"),
        ("SAMEA1234567", "https://www.ebi.ac.uk/ena/browser/view/SAMEA1234567"),
        ("ERR1234567", "https://www.ebi.ac.uk/ena/browser/view/ERR1234567"),
    ],
)
def test_an_accession_becomes_its_repositorys_landing_page(
    accession: str, iri: str
) -> None:
    assert _source(accession) == [iri]


def test_a_url_stays_as_it_is() -> None:
    assert _source("https://example.org/record/1") == ["https://example.org/record/1"]


def test_an_accession_of_no_known_repository_is_left_out() -> None:
    assert _source("XYZ-0001") == []


def test_both_predicates_carry_the_iri() -> None:
    from rdflib import Graph, URIRef
    from rdflib.namespace import DCTERMS, PROV

    from metaseed.dcat import DcatDataset
    from metaseed.dcat.serialize import to_turtle

    graph = Graph()
    graph.parse(
        data=to_turtle(
            DcatDataset(title="T", source=["PXD012345", "https://example.org/r"])
        ),
        format="turtle",
    )

    # A text value set directly on the model is left out, like a relation (#576).
    expected = {URIRef("https://example.org/r")}
    assert set(graph.objects(None, DCTERMS.source)) == expected
    assert set(graph.objects(None, PROV.wasDerivedFrom)) == expected
