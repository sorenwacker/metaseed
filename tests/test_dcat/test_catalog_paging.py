"""A catalogue too large to serve whole is served in Hydra-paged parts.

A harvester such as CKAN's walks ``hydra:next`` from page to page and reads
``hydra:totalItems`` to know how much there is. See docs/architecture/dcat.md,
*Paged catalogues*.
"""

from __future__ import annotations

import json

import pytest

from metaseed.dcat.model import DcatCatalog, DcatCatalogPage, DcatDataset

rdflib = pytest.importorskip("rdflib")
from rdflib import Literal, Namespace, URIRef  # noqa: E402
from rdflib.namespace import DCAT, RDF, XSD  # noqa: E402

from metaseed.dcat.serialize import to_graph, to_jsonld  # noqa: E402

HYDRA = Namespace("http://www.w3.org/ns/hydra/core#")
CATALOG = "https://hub.example.org/catalog"


def _catalog(page: DcatCatalogPage | None) -> DcatCatalog:
    return DcatCatalog(
        identifier=CATALOG,
        title="Releases",
        datasets=[DcatDataset(identifier="https://hub.example.org/releases/1")],
        page=page,
    )


def test_a_page_states_its_total_and_its_first_and_next_pages() -> None:
    page = DcatCatalogPage(
        view=f"{CATALOG}?after=a",
        total_items=250,
        first=CATALOG,
        next=f"{CATALOG}?after=b",
    )
    graph = to_graph(_catalog(page))

    view = URIRef(f"{CATALOG}?after=a")
    assert (URIRef(CATALOG), HYDRA.view, view) in graph
    assert (view, RDF.type, HYDRA.PartialCollectionView) in graph
    assert (view, HYDRA.totalItems, Literal(250, datatype=XSD.integer)) in graph
    assert (view, HYDRA.first, URIRef(CATALOG)) in graph
    assert (view, HYDRA.next, URIRef(f"{CATALOG}?after=b")) in graph


def test_the_last_page_has_no_next_link() -> None:
    page = DcatCatalogPage(view=f"{CATALOG}?after=z", total_items=250, first=CATALOG)
    graph = to_graph(_catalog(page))

    assert list(graph.objects(None, HYDRA.next)) == []
    assert (URIRef(f"{CATALOG}?after=z"), HYDRA.first, URIRef(CATALOG)) in graph


def test_an_unpaged_catalogue_says_nothing_about_paging() -> None:
    graph = to_graph(_catalog(None))

    assert list(graph.subjects(RDF.type, HYDRA.PartialCollectionView)) == []
    assert len(list(graph.objects(URIRef(CATALOG), DCAT.dataset))) == 1


def test_the_json_ld_names_hydra_by_its_prefix() -> None:
    page = DcatCatalogPage(view=f"{CATALOG}?after=a", total_items=3, first=CATALOG)
    document = json.loads(to_jsonld(_catalog(page)))

    assert document["@context"]["hydra"] == str(HYDRA)
