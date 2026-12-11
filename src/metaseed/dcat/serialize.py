"""Serialize the DCAT model to RDF (JSON-LD / Turtle).

Targets **DCAT 3** (the current W3C Recommendation). DCAT 2 and 3 share the
``http://www.w3.org/ns/dcat#`` namespace, so this is a question of which terms
are used, not of which IRI: see :data:`DCAT3`.

This is the only DCAT module that depends on ``rdflib``; it is imported lazily
(never from ``metaseed.dcat.__init__``) so the model and resolver remain usable
without the ``metaseed[dcat]`` extra installed.

See docs/architecture/dcat.md and issue #28.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, TypeGuard
from urllib.parse import quote

try:
    from rdflib import BNode, Graph, Literal, Namespace, URIRef
    from rdflib.namespace import DCAT, DCTERMS, FOAF, RDF, XSD
except (
    ModuleNotFoundError
) as exc:  # pragma: no cover - exercised only without the extra
    raise ModuleNotFoundError(
        "DCAT serialization requires rdflib. Install with: pip install 'metaseed[dcat]'"
    ) from exc

from metaseed.dcat.model import ADMS_STATUS

if TYPE_CHECKING:
    from rdflib.term import Node

    from metaseed.dcat.model import (
        DcatAgent,
        DcatCatalog,
        DcatCatalogPage,
        DcatContactPoint,
        DcatDataset,
        DcatDistribution,
    )

VCARD = Namespace("http://www.w3.org/2006/vcard/ns#")
PROV = Namespace("http://www.w3.org/ns/prov#")
DCAT3 = Namespace(str(DCAT))
"""The DCAT namespace, unvalidated, for terms newer than rdflib knows.

rdflib 7.6 ships ``DCAT`` as a closed list of 36 DCAT 2 terms: reaching
``DCAT.version`` (or ``DatasetSeries``, ``inSeries``, ``previousVersion``)
through it emits a spurious "not defined in namespace" warning even though
the term is valid DCAT 3. Same namespace IRI, so the emitted RDF is identical
either way; this just stops a correct term from looking like a typo.
"""
SPDX = Namespace("http://spdx.org/rdf/terms#")
ADMS = Namespace("http://www.w3.org/ns/adms#")
HYDRA = Namespace("http://www.w3.org/ns/hydra/core#")
_BASE = Namespace("urn:metaseed:")

# Minimal JSON-LD context — only the vocabularies the card actually uses, so the
# output is not padded with rdflib's full default namespace registry.
_JSONLD_CONTEXT: dict[str, str] = {
    "dcat": str(DCAT),
    "dct": str(DCTERMS),
    "foaf": str(FOAF),
    "vcard": str(VCARD),
    "spdx": str(SPDX),
    "prov": str(PROV),
    "adms": str(ADMS),
    "hydra": str(HYDRA),
}


# Characters that may not appear in an IRI (rdflib refuses to serialize these).
_INVALID_IRI = re.compile(r"""[\s<>"{}|\\^`]""")


def _iri_ok(value: str) -> bool:
    """Whether ``value`` is usable as an IRI (no whitespace or illegal chars)."""
    return bool(value) and _INVALID_IRI.search(value) is None


def _safe_uriref(value: str) -> Node:
    """A URIRef when ``value`` is a usable IRI, otherwise a plain literal."""
    return URIRef(value) if _iri_ok(value) else Literal(value)


def _node_for(identifier: str | None) -> Node:
    """A stable node IRI for a dataset/catalog, or a blank node if none.

    Identifiers that are already valid IRIs are used as-is; anything else is
    minted under ``urn:metaseed:`` with the local part percent-encoded, so a
    value such as ``"My Dataset 2024"`` still serializes to valid RDF.
    """
    if not identifier:
        return BNode()
    if ("://" in identifier or identifier.startswith("urn:")) and _iri_ok(identifier):
        return URIRef(identifier)
    return _BASE[quote(identifier, safe="-._~")]


def _uri_or_literal(value: str) -> Node:
    """Render a value as a URIRef when it is a usable IRI, else a literal."""
    return URIRef(value) if "://" in value and _iri_ok(value) else Literal(value)


def _add_typed(
    graph: Graph, subject: Node, predicate: URIRef, value: Node, cls: URIRef
) -> None:
    """Link ``value`` and give it the class DCAT-AP requires of it (#578).

    A SHACL validator reads a value's class only from an ``rdf:type`` in the
    graph, so an IRI is typed where it is linked. A literal cannot be typed and
    is linked as it is.
    """
    graph.add((subject, predicate, value))
    if isinstance(value, URIRef):
        graph.add((value, RDF.type, cls))


def _identifies(agent: DcatAgent | None) -> TypeGuard[DcatAgent]:
    """Whether an agent carries anything that identifies it.

    Any of name, URI or email is enough; requiring a name dropped a publisher
    identified by URI or email from the graph. Dataset and catalog publishers
    share this test so the two cannot drift.
    """
    return agent is not None and bool(agent.name or agent.uri or agent.email)


def _add_agent(graph: Graph, agent: DcatAgent) -> Node:
    """Add a ``foaf:Agent`` node and return it.

    Shared by dataset and catalog publishers so the two cannot drift: the
    catalog previously always minted a blank node, discarding a publisher URI
    the dataset would have honoured.
    """
    uri = agent.uri
    node = URIRef(uri) if uri and _iri_ok(uri) else BNode()
    graph.add((node, RDF.type, FOAF.Agent))
    if agent.name:
        graph.add((node, FOAF.name, Literal(agent.name)))
    if agent.email:
        graph.add((node, FOAF.mbox, Literal(agent.email)))
    return node


def _add_contact(graph: Graph, contact: DcatContactPoint) -> Node:
    node = BNode()
    graph.add((node, RDF.type, VCARD.Kind))
    if contact.name:
        graph.add((node, VCARD.fn, Literal(contact.name)))
    if contact.email:
        mailto = f"mailto:{contact.email}"
        graph.add(
            (
                node,
                VCARD.hasEmail,
                URIRef(mailto) if _iri_ok(mailto) else Literal(contact.email),
            )
        )
    return node


def _add_distribution(
    graph: Graph, dist: DcatDistribution, dataset_license: str | None = None
) -> Node:
    """Write one distribution; it carries the dataset's licence if it has none.

    DCAT-AP defines ``dct:license`` on the Distribution, where a harvester
    reads a dataset's licence (#586).
    """
    node = BNode()
    graph.add((node, RDF.type, DCAT.Distribution))
    if dist.title:
        graph.add((node, DCTERMS.title, Literal(dist.title)))
    if dist.access_url:
        graph.add((node, DCAT.accessURL, _safe_uriref(dist.access_url)))
    if dist.download_url:
        graph.add((node, DCAT.downloadURL, _safe_uriref(dist.download_url)))
    if dist.media_type:
        graph.add((node, DCAT.mediaType, Literal(dist.media_type)))
    if dist.format:
        graph.add((node, DCTERMS["format"], Literal(dist.format)))
    if dist.byte_size is not None:
        graph.add((node, DCAT.byteSize, Literal(dist.byte_size)))
    license_ = dist.license or dataset_license
    if license_:
        _add_typed(
            graph,
            node,
            DCTERMS.license,
            _uri_or_literal(license_),
            DCTERMS.LicenseDocument,
        )
    if dist.checksum:
        cs = BNode()
        graph.add((cs, RDF.type, SPDX.Checksum))
        graph.add((cs, SPDX.algorithm, Literal(dist.checksum.algorithm)))
        graph.add((cs, SPDX.checksumValue, Literal(dist.checksum.value)))
        graph.add((node, SPDX.checksum, cs))
    return node


def _add_provenance(graph: Graph, node: Node, dataset: DcatDataset) -> None:
    """Emit where this dataset came from and which version it is."""
    if dataset.version:
        graph.add((node, DCAT3.version, Literal(dataset.version)))
    if dataset.is_version_of:
        graph.add((node, DCTERMS.isVersionOf, _uri_or_literal(dataset.is_version_of)))
    if dataset.previous_version:
        graph.add(
            (node, DCAT3.previousVersion, _uri_or_literal(dataset.previous_version))
        )
    if dataset.status:
        graph.add((node, ADMS.status, URIRef(ADMS_STATUS[dataset.status])))
    for origin in dataset.source:
        # Both predicates, one object: dct:source is the DCAT-AP reader's term
        # and prov:wasDerivedFrom the provenance reader's, for the same fact.
        # DCAT-AP requires an IRI; text a caller set is left out (#580).
        if "://" not in origin or not _iri_ok(origin):
            continue
        graph.add((node, DCTERMS.source, URIRef(origin)))
        graph.add((node, PROV.wasDerivedFrom, URIRef(origin)))
    for standard in dataset.conforms_to:
        _add_typed(
            graph, node, DCTERMS.conformsTo, _uri_or_literal(standard), DCTERMS.Standard
        )


def _add_landing_page(graph: Graph, node: Node, url: str) -> None:
    """Link the landing page, typed as DCAT-AP requires."""
    page = _safe_uriref(url)
    graph.add((node, DCAT.landingPage, page))
    # DCAT-AP requires the page to be a foaf:Document; without the type a
    # published record fails its shapes. A literal cannot carry a type.
    if isinstance(page, URIRef):
        graph.add((page, RDF.type, FOAF.Document))


def _add_agents(graph: Graph, node: Node, dataset: DcatDataset) -> None:
    """Emit the dataset's publisher and creators."""
    if _identifies(dataset.publisher):
        graph.add((node, DCTERMS.publisher, _add_agent(graph, dataset.publisher)))
    for creator in dataset.creators:
        if _identifies(creator):
            graph.add((node, DCTERMS.creator, _add_agent(graph, creator)))
    for contributor in dataset.contributors:
        if _identifies(contributor):
            graph.add((node, DCTERMS.contributor, _add_agent(graph, contributor)))


def _add_dataset(graph: Graph, dataset: DcatDataset) -> Node:
    node = _node_for(dataset.identifier)
    graph.add((node, RDF.type, DCAT.Dataset))
    if dataset.identifier:
        graph.add((node, DCTERMS.identifier, Literal(dataset.identifier)))
    if dataset.title:
        graph.add((node, DCTERMS.title, Literal(dataset.title)))
    if dataset.description:
        graph.add((node, DCTERMS.description, Literal(dataset.description)))
    if dataset.issued:
        graph.add((node, DCTERMS.issued, Literal(dataset.issued)))
    if dataset.modified:
        graph.add((node, DCTERMS.modified, Literal(dataset.modified)))
    if dataset.license:
        _add_typed(
            graph,
            node,
            DCTERMS.license,
            _uri_or_literal(dataset.license),
            DCTERMS.LicenseDocument,
        )
    if dataset.access_rights:
        _add_typed(
            graph,
            node,
            DCTERMS.accessRights,
            _uri_or_literal(dataset.access_rights),
            DCTERMS.RightsStatement,
        )
    if dataset.landing_page:
        _add_landing_page(graph, node, dataset.landing_page)
    for keyword in dataset.keywords:
        graph.add((node, DCAT.keyword, Literal(keyword)))
    for theme in dataset.themes:
        graph.add((node, DCAT.theme, _uri_or_literal(theme)))
    for relation in dataset.related:
        # DCAT-AP requires an IRI; the resolver writes one, and a value a caller
        # set that is none is left out rather than written as text (#576).
        if "://" in relation and _iri_ok(relation):
            graph.add((node, DCTERMS.relation, URIRef(relation)))
    _add_provenance(graph, node, dataset)
    _add_agents(graph, node, dataset)
    if dataset.contact_point:
        graph.add((node, DCAT.contactPoint, _add_contact(graph, dataset.contact_point)))
    for dist in dataset.distributions:
        graph.add(
            (node, DCAT.distribution, _add_distribution(graph, dist, dataset.license))
        )
    return node


def _add_catalog(graph: Graph, catalog: DcatCatalog) -> Node:
    node = _node_for(catalog.identifier)
    graph.add((node, RDF.type, DCAT.Catalog))
    if catalog.title:
        graph.add((node, DCTERMS.title, Literal(catalog.title)))
    if catalog.description:
        graph.add((node, DCTERMS.description, Literal(catalog.description)))
    if catalog.homepage:
        _add_typed(
            graph, node, FOAF.homepage, _safe_uriref(catalog.homepage), FOAF.Document
        )
    if _identifies(catalog.publisher):
        graph.add((node, DCTERMS.publisher, _add_agent(graph, catalog.publisher)))
    for dataset in catalog.datasets:
        graph.add((node, DCAT.dataset, _add_dataset(graph, dataset)))
    if catalog.page is not None:
        _add_page(graph, node, catalog.page)
    return node


def _add_page(graph: Graph, catalog: Node, page: DcatCatalogPage) -> None:
    """Link ``catalog`` to the page being served, in Hydra paging terms."""
    view = _safe_uriref(page.view)
    graph.add((catalog, HYDRA.view, view))
    graph.add((view, RDF.type, HYDRA.PartialCollectionView))
    graph.add((view, HYDRA.totalItems, Literal(page.total_items, datatype=XSD.integer)))
    graph.add((view, HYDRA.first, _safe_uriref(page.first)))
    if page.next:
        graph.add((view, HYDRA.next, _safe_uriref(page.next)))


def to_graph(obj: DcatCatalog | DcatDataset) -> Graph:
    """Build an RDF graph for a :class:`DcatCatalog` or :class:`DcatDataset`."""
    from metaseed.dcat.model import DcatCatalog

    graph = Graph()
    graph.bind("dcat", DCAT)
    graph.bind("dct", DCTERMS)
    graph.bind("foaf", FOAF)
    graph.bind("vcard", VCARD)
    graph.bind("prov", PROV)
    graph.bind("hydra", HYDRA)
    if isinstance(obj, DcatCatalog):
        _add_catalog(graph, obj)
    else:
        _add_dataset(graph, obj)
    return graph


def to_turtle(obj: DcatCatalog | DcatDataset) -> str:
    """Serialize to Turtle."""
    return to_graph(obj).serialize(format="turtle")


def to_jsonld(obj: DcatCatalog | DcatDataset) -> str:
    """Serialize to JSON-LD with a minimal, card-specific @context."""
    return to_graph(obj).serialize(format="json-ld", context=_JSONLD_CONTEXT)
