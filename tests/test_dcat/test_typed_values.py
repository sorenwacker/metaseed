"""Values DCAT-AP constrains by class carry their type (#578).

See docs/architecture/dcat.md, *Typed values*.
"""

from __future__ import annotations

from rdflib import RDF, Graph, URIRef
from rdflib.namespace import DCTERMS, FOAF

from metaseed.dcat import DcatAgent, DcatCatalog, DcatDataset, DcatDistribution
from metaseed.dcat.serialize import to_turtle

_RESTRICTED = "http://publications.europa.eu/resource/authority/access-right/RESTRICTED"
_LICENCE = "https://spdx.org/licenses/CC-BY-4.0.html"
_STANDARD = "https://example.org/standards/miappe-1.2"


def _graph(obj: object) -> Graph:
    graph = Graph()
    graph.parse(data=to_turtle(obj), format="turtle")
    return graph


def _dataset() -> DcatDataset:
    return DcatDataset(
        title="T",
        description="D",
        access_rights=_RESTRICTED,
        conforms_to=[_STANDARD],
        distributions=[
            DcatDistribution(
                download_url="https://example.org/d.json", license=_LICENCE
            )
        ],
    )


def test_access_rights_are_a_rights_statement() -> None:
    graph = _graph(_dataset())

    assert (URIRef(_RESTRICTED), RDF.type, DCTERMS.RightsStatement) in graph


def test_a_distributions_licence_is_a_licence_document() -> None:
    graph = _graph(_dataset())

    assert (URIRef(_LICENCE), RDF.type, DCTERMS.LicenseDocument) in graph


def test_a_standard_conformed_to_is_a_standard() -> None:
    graph = _graph(_dataset())

    assert (URIRef(_STANDARD), RDF.type, DCTERMS.Standard) in graph


def test_a_catalogue_homepage_is_a_document() -> None:
    graph = _graph(
        DcatCatalog(
            title="C",
            description="D",
            homepage="https://example.org/",
            publisher=DcatAgent(name="P", uri="https://example.org/p"),
            datasets=[_dataset()],
        )
    )

    assert (URIRef("https://example.org/"), RDF.type, FOAF.Document) in graph
