"""Related publications become IRIs in the DCAT record (#576).

DCAT-AP requires ``dct:relation`` to be an IRI; see docs/architecture/dcat.md,
*Related publications*.
"""

from __future__ import annotations

from typing import Any

import pytest

from metaseed.dcat import build_dcat_dataset
from metaseed.specs.schema import FieldSpec, FieldType


def _related(
    value: Any, *, name: str = "publications", term: str | None = None
) -> list[str]:
    field = FieldSpec(
        name=name,
        type=FieldType.LIST,
        items="string",
        dcat="dct:relation",
        ontology_term=term,
    )
    return build_dcat_dataset(root_fields=[field], root_entity={name: value}).related


@pytest.mark.parametrize(
    "value",
    [
        "doi:10.1234/example.2024.001",
        "10.1234/example.2024.001",
        "https://doi.org/10.1234/example.2024.001",
        "https://dx.doi.org/10.1234/example.2024.001",
        "DOI: 10.1234/example.2024.001",
    ],
)
def test_a_doi_becomes_its_doi_org_iri(value: str) -> None:
    assert _related([value]) == ["https://doi.org/10.1234/example.2024.001"]


def test_a_url_stays_as_it_is() -> None:
    assert _related(["https://example.org/paper"]) == ["https://example.org/paper"]


def test_a_pmid_prefix_marks_a_pubmed_id_in_any_field() -> None:
    assert _related(["PMID:38123456"]) == ["https://pubmed.ncbi.nlm.nih.gov/38123456/"]


def test_a_bare_number_is_a_pubmed_id_in_a_pubmed_field() -> None:
    assert _related(["38123456"], name="pubmed_ids") == [
        "https://pubmed.ncbi.nlm.nih.gov/38123456/"
    ]
    assert _related(["38123456"], name="refs", term="SRA:pubmed_id") == [
        "https://pubmed.ncbi.nlm.nih.gov/38123456/"
    ]


def test_a_bare_number_elsewhere_identifies_nothing() -> None:
    assert _related(["38123456"]) == []


def test_a_nested_publication_gives_its_doi_else_its_pubmed_id() -> None:
    publications = [
        {"doi": "10.1234/abc", "pubmed_id": "12345", "title": "A paper"},
        {"doi": "", "pubmed_id": "67890", "title": "Another paper"},
        {"title": "A paper with no identifier"},
    ]

    assert _related(publications) == [
        "https://doi.org/10.1234/abc",
        "https://pubmed.ncbi.nlm.nih.gov/67890/",
    ]


def test_a_citation_written_as_text_is_left_out() -> None:
    assert _related(["Smith et al. (2020) Plant Journal 12:34"]) == []


def test_a_single_value_is_read_like_a_list() -> None:
    assert _related("doi:10.1234/x") == ["https://doi.org/10.1234/x"]


def test_the_serializer_never_writes_a_relation_as_text() -> None:
    # A caller building the model directly is held to the same rule.
    from rdflib import Graph, Literal
    from rdflib.namespace import DCTERMS

    from metaseed.dcat import DcatDataset
    from metaseed.dcat.serialize import to_turtle

    graph = Graph()
    graph.parse(
        data=to_turtle(
            DcatDataset(title="T", related=["not an iri", "https://example.org/p"])
        ),
        format="turtle",
    )

    values = list(graph.objects(None, DCTERMS.relation))
    assert [str(v) for v in values] == ["https://example.org/p"]
    assert not any(isinstance(v, Literal) for v in values)
