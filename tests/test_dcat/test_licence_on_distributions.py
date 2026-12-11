"""Each distribution carries the licence, where DCAT-AP defines it (#586).

The licence was written on the ``dcat:Dataset`` only. DCAT 3 allows that, but
DCAT-AP defines ``dct:license`` on the Distribution, and a harvester such as
data.europa.eu reads a dataset's licence from its distributions, so it showed
the dataset as unlicensed. See docs/architecture/dcat.md, *Where the licence
goes*.
"""

from __future__ import annotations

from rdflib import RDF, Graph, URIRef
from rdflib.namespace import DCAT, DCTERMS

from metaseed.dcat import DcatDataset, DcatDistribution
from metaseed.dcat.publication import PublicationContext, build_published_dataset
from metaseed.dcat.serialize import to_turtle

_CC_BY = "https://spdx.org/licenses/CC-BY-4.0.html"
_CC0 = "https://spdx.org/licenses/CC0-1.0.html"


def _graph(dataset: DcatDataset) -> Graph:
    graph = Graph()
    graph.parse(data=to_turtle(dataset), format="turtle")
    return graph


def _distribution_licences(graph: Graph) -> list[set[URIRef]]:
    return [
        set(graph.objects(dist, DCTERMS.license))
        for dist in graph.subjects(RDF.type, DCAT.Distribution)
    ]


def test_a_distribution_without_a_licence_carries_the_datasets() -> None:
    graph = _graph(
        DcatDataset(
            title="T",
            description="D",
            license=_CC_BY,
            distributions=[DcatDistribution(download_url="https://example.org/d.json")],
        )
    )

    assert _distribution_licences(graph) == [{URIRef(_CC_BY)}]
    assert (URIRef(_CC_BY), RDF.type, DCTERMS.LicenseDocument) in graph


def test_a_distribution_keeps_its_own_licence() -> None:
    graph = _graph(
        DcatDataset(
            title="T",
            description="D",
            license=_CC_BY,
            distributions=[
                DcatDistribution(
                    download_url="https://example.org/d.json", license=_CC0
                ),
                DcatDistribution(download_url="https://example.org/d.csv"),
            ],
        )
    )

    assert sorted(_distribution_licences(graph), key=str) == sorted(
        [{URIRef(_CC0)}, {URIRef(_CC_BY)}], key=str
    )


def test_without_a_distribution_the_licence_stays_on_the_dataset_typed() -> None:
    graph = _graph(DcatDataset(title="T", description="D", license=_CC_BY))

    (dataset,) = graph.subjects(RDF.type, DCAT.Dataset)
    assert (dataset, DCTERMS.license, URIRef(_CC_BY)) in graph
    assert (URIRef(_CC_BY), RDF.type, DCTERMS.LicenseDocument) in graph


def test_a_published_records_distributions_carry_the_release_licence() -> None:
    published = build_published_dataset(
        DcatDataset(title="T", description="D"),
        PublicationContext(
            landing_page="https://data.example.org/d/abc123",
            license="CC-BY-4.0",
            distributions=[
                DcatDistribution(download_url="https://data.example.org/d/abc123.json")
            ],
        ),
    )

    licences = _distribution_licences(_graph(published))

    assert licences and all(licences), "every distribution names a licence"
    assert all("CC-BY-4.0" in str(next(iter(found))) for found in licences)
