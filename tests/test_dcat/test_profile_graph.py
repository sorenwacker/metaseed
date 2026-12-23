"""A DCAT-native profile exports the dataset's own graph (#575, docs/architecture/dcat.md).

A profile whose root is a ``dcat:Catalog`` already is a catalogue record. Its
export was a card built from the root's ``dcat`` annotations: one blank
``dcat:Dataset`` without the catalogue's datasets, distributions or agents.
"""

from __future__ import annotations

from typing import Any

import pytest
import rdflib

from metaseed import MetaseedClient
from metaseed.dcat.export import to_dcat
from metaseed.dcat.profile_graph import profile_graph

DCAT = rdflib.Namespace("http://www.w3.org/ns/dcat#")
DCT = rdflib.Namespace("http://purl.org/dc/terms/")
VCARD = rdflib.Namespace("http://www.w3.org/2006/vcard/ns#")
XSD = rdflib.XSD
CATALOG = rdflib.URIRef("https://example.org/catalog/test-1")
DATASET = rdflib.URIRef("https://example.org/dataset/test-1")


def _profile(**extra: Any) -> dict[str, Any]:
    """A Catalog holding Datasets and a contact point, in DCAT terms."""
    return {
        "version": "1.0",
        "name": "test-catalogue",
        "root_entity": "Catalog",
        **extra,
        "entities": {
            "Catalog": {
                "ontology_term": "dcat:Catalog",
                "fields": [
                    {
                        "name": "identifier",
                        "type": "string",
                        "is_identifier": True,
                        "example": "x",
                    },
                    {
                        "name": "title",
                        "type": "string",
                        "ontology_term": "dct:title",
                        "example": "x",
                    },
                    {
                        "name": "dataset",
                        "type": "list",
                        "items": "Dataset",
                        "ontology_term": "dcat:dataset",
                    },
                    {
                        "name": "contact_point",
                        "type": "entity",
                        "items": "Kind",
                        "ontology_term": "dcat:contactPoint",
                    },
                ],
            },
            "Dataset": {
                "ontology_term": "dcat:Dataset",
                "fields": [
                    {
                        "name": "identifier",
                        "type": "string",
                        "is_identifier": True,
                        "example": "x",
                    },
                    {
                        "name": "issued",
                        "type": "datetime",
                        "ontology_term": "dct:issued",
                        "example": "2025-01-01T00:00:00Z",
                    },
                    {
                        "name": "landing_page",
                        "type": "uri",
                        "ontology_term": "dcat:landingPage",
                        "example": "https://example.org",
                    },
                    {
                        "name": "records",
                        "type": "integer",
                        "ontology_term": "healthdcatap:numberOfRecords",
                        "constraints": {"minimum": 0},
                        "example": 1,
                    },
                    {
                        "name": "rank",
                        "type": "integer",
                        "ontology_term": "dcat:rank",
                        "example": 1,
                    },
                    {
                        "name": "resolution",
                        "type": "string",
                        "ontology_term": "dcat:temporalResolution",
                        "example": "P1D",
                    },
                ],
            },
            "Kind": {
                "ontology_term": "vcard:Kind",
                "fields": [
                    {
                        "name": "email",
                        "type": "string",
                        "ontology_term": "vcard:hasEmail",
                        "example": "x@example.org",
                    },
                ],
            },
        },
    }


def _client(profile: dict[str, Any] | None = None) -> MetaseedClient:
    client = MetaseedClient.from_spec(profile or _profile())
    client.load_nested(
        {
            "identifier": str(CATALOG),
            "title": "A test catalogue",
            "contact_point": {"email": "data@example.org"},
            "dataset": [
                {
                    "identifier": str(DATASET),
                    "issued": "2025-01-15T09:00:00Z",
                    "landing_page": "https://example.org/dataset/test-1/page",
                    "records": 12,
                    "rank": -3,
                    "resolution": "P1D",
                }
            ],
        }
    )
    return client


def test_each_record_is_a_node_of_its_class_named_by_its_iri() -> None:
    graph = profile_graph(_client())

    assert (CATALOG, rdflib.RDF.type, DCAT.Catalog) in graph
    assert (DATASET, rdflib.RDF.type, DCAT.Dataset) in graph


def test_a_nested_record_is_linked_by_its_parent_field_s_property() -> None:
    graph = profile_graph(_client())

    assert (CATALOG, DCAT.dataset, DATASET) in graph
    (contact,) = graph.objects(CATALOG, DCAT.contactPoint)
    assert isinstance(contact, rdflib.BNode)
    assert (contact, rdflib.RDF.type, VCARD.Kind) in graph


def test_an_identifier_that_links_elsewhere_does_not_name_the_record() -> None:
    """A quality certificate's identifier is its ``oa:hasBody``, another resource."""
    profile = _profile()
    profile["entities"]["Kind"]["fields"][0]["is_identifier"] = True
    profile["entities"]["Kind"]["fields"][0]["ontology_term"] = "foaf:page"
    client = MetaseedClient.from_spec(profile)
    client.load_nested(
        {
            "identifier": str(CATALOG),
            "contact_point": {"email": "https://example.org/contact"},
        }
    )

    graph = profile_graph(client)

    (contact,) = graph.objects(CATALOG, DCAT.contactPoint)
    assert isinstance(contact, rdflib.BNode)


def test_a_field_without_a_term_is_not_written() -> None:
    graph = profile_graph(_client())

    assert not any(str(o) == str(CATALOG) for o in graph.objects(CATALOG, None))


@pytest.mark.parametrize(
    "prop,datatype",
    [
        (DCT.issued, XSD.dateTime),
        (
            rdflib.URIRef("http://healthdataportal.eu/ns/health#numberOfRecords"),
            XSD.nonNegativeInteger,
        ),
        (DCAT.rank, XSD.integer),
        (DCAT.temporalResolution, XSD.duration),
    ],
)
def test_a_value_is_typed_by_its_field_and_its_vocabulary(
    prop: rdflib.URIRef, datatype: rdflib.URIRef
) -> None:
    graph = profile_graph(_client())

    (value,) = graph.objects(DATASET, prop)
    assert value.datatype == datatype


def test_a_uri_is_an_iri() -> None:
    graph = profile_graph(_client())

    assert (
        DATASET,
        DCAT.landingPage,
        rdflib.URIRef("https://example.org/dataset/test-1/page"),
    ) in graph


def test_a_plain_address_is_written_as_a_mailto_iri() -> None:
    graph = profile_graph(_client())

    (contact,) = graph.objects(CATALOG, DCAT.contactPoint)
    assert list(graph.objects(contact, VCARD.hasEmail)) == [
        rdflib.URIRef("mailto:data@example.org")
    ]


def test_a_profile_s_declared_prefix_wins() -> None:
    profile = _profile(
        ontologies={"dct": {"name": "Test terms", "uri": "https://example.org/terms/"}}
    )

    graph = profile_graph(_client(profile))

    assert (CATALOG, rdflib.URIRef("https://example.org/terms/title"), None) in graph


def test_a_term_with_an_unknown_prefix_is_refused_by_name() -> None:
    profile = _profile()
    profile["entities"]["Dataset"]["fields"][1]["ontology_term"] = "unknownvocab:issued"

    with pytest.raises(ValueError, match="unknownvocab:issued"):
        profile_graph(_client(profile))


def test_the_dcat_export_of_a_dcat_native_profile_is_its_graph() -> None:
    graph = rdflib.Graph().parse(data=to_dcat(_client())["dcat.ttl"], format="turtle")

    assert (CATALOG, DCAT.dataset, DATASET) in graph
