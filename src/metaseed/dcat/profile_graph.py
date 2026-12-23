"""A dataset as RDF in the terms its profile declares: the DCAT export of a DCAT-native profile.

A profile that is itself a DCAT application profile (health-ri-core) gives each
entity its class and each field its property, so its dataset already is the
catalogue record. The rules are in docs/architecture/dcat.md, *A DCAT-native
profile's graph* (#575).

Imported lazily, as ``metaseed.dcat.serialize`` is: ``rdflib`` ships behind
the ``metaseed[dcat]`` extra.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Any

try:
    from rdflib import BNode, Graph, Literal, URIRef
    from rdflib.namespace import RDF, XSD
except (
    ModuleNotFoundError
) as exc:  # pragma: no cover - exercised only without the extra
    raise ModuleNotFoundError(
        "DCAT serialization requires rdflib. Install with: pip install 'metaseed[dcat]'"
    ) from exc

from metaseed.specs.schema import identifying_field

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient
    from metaseed.api.entities import EntityNode
    from metaseed.specs.schema import FieldSpec, ProfileSpec

__all__ = ["VOCABULARIES", "is_dcat_native", "profile_graph"]

#: The DCAT-AP and HealthDCAT-AP vocabularies a term's prefix resolves to when
#: the profile declares no IRI for it, as the Health-RI core shapes bind them.
VOCABULARIES = MappingProxyType(
    {
        "adms": "http://www.w3.org/ns/adms#",
        "dcat": "http://www.w3.org/ns/dcat#",
        "dcatap": "http://data.europa.eu/r5r/",
        "dct": "http://purl.org/dc/terms/",
        "dpv": "https://w3id.org/dpv#",
        "dqv": "http://www.w3.org/ns/dqv#",
        "foaf": "http://xmlns.com/foaf/0.1/",
        "healthdcatap": "http://healthdataportal.eu/ns/health#",
        "oa": "http://www.w3.org/ns/oa#",
        "prov": "http://www.w3.org/ns/prov#",
        "skos": "http://www.w3.org/2004/02/skos/core#",
        "spdx": "http://spdx.org/rdf/terms#",
        "vcard": "http://www.w3.org/2006/vcard/ns#",
    }
)

_DCAT_CATALOG = f"{VOCABULARIES['dcat']}Catalog"

#: Ranges the field type cannot state, from the vocabularies themselves.
_EMAIL = frozenset({f"{VOCABULARIES['foaf']}mbox", f"{VOCABULARIES['vcard']}hasEmail"})
_LITERAL_RANGES = MappingProxyType(
    {
        f"{VOCABULARIES['dcat']}temporalResolution": XSD.duration,
        f"{VOCABULARIES['spdx']}checksumValue": XSD.hexBinary,
    }
)


def _ranges() -> dict[str, str]:
    """Property to the class DCAT-AP 3.0.1 requires of an IRI it links to.

    A SHACL validator reads a value's class only from an ``rdf:type`` in the
    graph, so an IRI is typed where it is linked, as the card serializer types
    its values (#578). A class whose shape requires properties metaseed has not
    read for the linked IRI is left out, so the export claims nothing it cannot
    back: a Dataset, Catalog or Distribution must carry a title and a
    description, a ``skos:Concept`` a ``skos:prefLabel`` and a
    ``skos:ConceptScheme`` a title.
    """
    dct, dcat, foaf = VOCABULARIES["dct"], VOCABULARIES["dcat"], VOCABULARIES["foaf"]
    spdx = VOCABULARIES["spdx"]
    rdfs = "http://www.w3.org/2000/01/rdf-schema#"
    return {
        f"{dct}accessRights": f"{dct}RightsStatement",
        f"{dct}rights": f"{dct}RightsStatement",
        f"{dct}accrualPeriodicity": f"{dct}Frequency",
        f"{dct}conformsTo": f"{dct}Standard",
        f"{dct}format": f"{dct}MediaTypeOrExtent",
        f"{dct}language": f"{dct}LinguisticSystem",
        f"{dct}license": f"{dct}LicenseDocument",
        f"{dct}spatial": f"{dct}Location",
        f"{dcat}compressFormat": f"{dct}MediaType",
        f"{dcat}mediaType": f"{dct}MediaType",
        f"{dcat}packageFormat": f"{dct}MediaType",
        f"{dcat}endpointDescription": f"{rdfs}Resource",
        f"{dcat}endpointURL": f"{rdfs}Resource",
        f"{dcat}hadRole": f"{dcat}Role",
        f"{dcat}landingPage": f"{foaf}Document",
        f"{foaf}homepage": f"{foaf}Document",
        f"{foaf}page": f"{foaf}Document",
        f"{VOCABULARIES['dcatap']}applicableLegislation": (
            "http://data.europa.eu/eli/ontology#LegalResource"
        ),
        f"{VOCABULARIES['prov']}wasGeneratedBy": f"{VOCABULARIES['prov']}Activity",
        f"{spdx}algorithm": f"{spdx}ChecksumAlgorithm",
    }


_RANGES = MappingProxyType(_ranges())

#: The terms under which an identifier field names its own record: none (a
#: local identifier) or ``dct:identifier``. Under any other term the value
#: links to another resource, as a quality certificate's ``oa:hasBody`` does,
#: and naming the record by it would merge the two.
_OWN_IDENTIFIER = frozenset({None, "dct:identifier"})

_DATATYPES = MappingProxyType(
    {
        "date": XSD.date,
        "datetime": XSD.dateTime,
        "float": XSD.decimal,
        "boolean": XSD.boolean,
    }
)


def _prefixes(spec: ProfileSpec) -> dict[str, str]:
    """Prefix to IRI: the profile's declared ``ontologies`` over the vocabularies."""
    declared = {key: o.uri for key, o in (spec.ontologies or {}).items() if o.uri}
    return {**VOCABULARIES, **declared}


def _iri(term: str, prefixes: dict[str, str]) -> str | None:
    prefix, sep, local = term.partition(":")
    if not sep or prefix not in prefixes:
        return None
    return prefixes[prefix] + local


def is_dcat_native(spec: ProfileSpec) -> bool:
    """Whether the profile's root entity is a ``dcat:Catalog``.

    Args:
        spec: The profile.

    Returns:
        True when the dataset is itself a catalogue record.
    """
    root = spec.entities.get(spec.root_entity)
    term = root.ontology_term if root else None
    return bool(term) and _iri(str(term), _prefixes(spec)) == _DCAT_CATALOG


def _unresolved(spec: ProfileSpec, prefixes: dict[str, str]) -> list[str]:
    """Every class and property term whose prefix names no IRI."""
    terms = [
        term
        for entity in spec.entities.values()
        for term in [entity.ontology_term, *(f.ontology_term for f in entity.fields)]
        if term
    ]
    return sorted({term for term in terms if _iri(term, prefixes) is None})


def _value(field: FieldSpec, prop: str, value: Any) -> URIRef | Literal:
    """One value as the node or literal its field and property call for."""
    kind = field.items if field.type.value == "list" else field.type.value
    if prop in _EMAIL:
        text = str(value)
        return URIRef(text if text.startswith("mailto:") else f"mailto:{text}")
    if prop in _LITERAL_RANGES:
        return Literal(str(value), datatype=_LITERAL_RANGES[prop])
    if kind == "uri":
        return URIRef(str(value))
    if kind == "integer":
        minimum = field.constraints.minimum if field.constraints else None
        natural = minimum is not None and minimum >= 0
        return Literal(
            int(value), datatype=XSD.nonNegativeInteger if natural else XSD.integer
        )
    datatype = _DATATYPES.get(kind or "")
    return Literal(value, datatype=datatype) if datatype else Literal(value)


class _Writer:
    """Writes one dataset's records into a graph."""

    def __init__(
        self, client: MetaseedClient, spec: ProfileSpec, prefixes: dict[str, str]
    ) -> None:
        self._client = client
        self._spec = spec
        self._prefixes = prefixes
        self.graph = Graph()
        for prefix, iri in prefixes.items():
            self.graph.bind(prefix, iri)

    def _term(self, term: str) -> URIRef:
        return URIRef(str(_iri(term, self._prefixes)))

    def record(self, node: EntityNode) -> URIRef | BNode:
        """Write ``node`` and the records nested under it; return its subject."""
        entity = self._spec.entities[node.entity_type]
        data = self._client.get_entity_data(node.id)
        identifier = identifying_field(entity.fields)
        names_itself = (
            identifier is not None and identifier.ontology_term in _OWN_IDENTIFIER
        )
        name = data.get(identifier.name) if identifier and names_itself else None
        subject: URIRef | BNode = (
            URIRef(name)
            if isinstance(name, str) and name.startswith(("http://", "https://"))
            else BNode()
        )
        if entity.ontology_term:
            self.graph.add((subject, RDF.type, self._term(entity.ontology_term)))
        for field in entity.fields:
            if not field.ontology_term or field.items in self._spec.entities:
                continue
            prop = str(_iri(field.ontology_term, self._prefixes))
            values = data.get(field.name)
            for value in values if isinstance(values, list) else [values]:
                if value in (None, ""):
                    continue
                obj = _value(field, prop, value)
                self.graph.add((subject, URIRef(prop), obj))
                if isinstance(obj, URIRef) and prop in _RANGES:
                    self.graph.add((obj, RDF.type, URIRef(_RANGES[prop])))
        fields = {f.name: f for f in entity.fields}
        for child in node.children:
            holder = fields.get(child.parent_field or "")
            child_subject = self.record(child)
            if holder is not None and holder.ontology_term:
                self.graph.add(
                    (subject, self._term(holder.ontology_term), child_subject)
                )
        return subject


def profile_graph(client: MetaseedClient) -> Graph:
    """The client's dataset as RDF in the classes and properties of its profile.

    Args:
        client: A client holding the dataset.

    Returns:
        The graph: each record a node of its entity's class, each field with
        an ontology term a property, each nested record linked by its parent
        field's property.

    Raises:
        ValueError: If a class or property term has a prefix that neither the
            profile's ``ontologies`` nor :data:`VOCABULARIES` names.
    """
    spec = client.profile_spec
    prefixes = _prefixes(spec)
    unresolved = _unresolved(spec, prefixes)
    if unresolved:
        raise ValueError(
            f"profile {spec.name} {spec.version} names terms without a known prefix IRI: "
            + ", ".join(unresolved)
        )
    writer = _Writer(client, spec, prefixes)
    for root in client.get_tree():
        writer.record(root)
    return writer.graph
