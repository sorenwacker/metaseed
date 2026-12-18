"""Generate FAIR Data Station Turtle RDF from a metaseed ISA dataset.

FAIRDOM-SEEK imports this format natively via "Import from FAIR Data Station":
it builds the whole ISA structure (Investigation → Study → Assay/Sample) and
derives Extended Metadata Types from the RDF's non-core property definitions.

The emitted graph has two parts, mirroring SEEK's reader
(``lib/seek/fair_data_station/``):

- **instances** — one resource per entity, typed ``jerm:<Type>``, linked by
  ``jerm:hasPart``, with ``schema:identifier``/``title``/``description`` and one
  triple per populated field;
- **property definitions** — each field property declared ``rdf:type
  rdf:Property`` with ``rdfs:label``, ``schema:description``,
  ``schema:valuePattern`` (from the field's regex/constraint) and
  ``schema:valueRequired`` — SEEK turns these into Extended Metadata attributes.

SEEK reads the ISA hierarchy *positionally* — Investigation → Study →
ObservationUnit → Sample → Assay — not by ``rdf:type``, so a Study's children are
read as ObservationUnits whatever they claim to be. Profiles do not model that
level, treating the observation unit as carried by the sample, so this exporter
synthesises one ``ppeo:observation_unit`` per Sample beneath a Study. Without it a
Sample is read as an empty ObservationUnit and neither it nor its Assays arrive,
since SEEK reaches Assays through ``observation_units -> samples -> assays``.

Known limitation: a property definition uses one global
``schema:<field>`` URI, so a field name reused across entities with different
constraints resolves to a single (last-written) definition.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, Any

try:
    from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
except (
    ModuleNotFoundError
) as exc:  # pragma: no cover - exercised only without the extra
    raise ModuleNotFoundError(
        "SEEK FAIR Data Station export requires rdflib. "
        "Install with: pip install 'metaseed[seek]'"
    ) from exc

from metaseed.seek.naming import namespace_iri, property_iris
from metaseed.seek.roles import JERM_CLASSES as _JERM
from metaseed.seek.roles import (
    entity_jerm_class,
    fair_ds_package_name,
    role_from_annotation,
    unmapped_entities,
)
from metaseed.specs.taxon import export_values

if TYPE_CHECKING:
    from metaseed.api.client import MetaseedClient
    from metaseed.specs.schema import FieldSpec, ProfileSpec

# Core fields emitted as native schema.org triples (or the identifier), so they
# do not get a property definition of their own.
from metaseed.seek.values import is_seek_attribute, title_of

logger = logging.getLogger(__name__)

JERM = Namespace("http://jermontology.org/ontology/JERMOntology#")
# MIAPPE's ontology. SEEK types the ObservationUnit level from PPEO while the
# rest of the ISA hierarchy is JERM.
PPEO = Namespace("http://purl.org/ppeo/PPEO.owl#")
SCHEMA = Namespace("http://schema.org/")
FAIR = Namespace("http://fairbydesign.nl/ontology/")
_BASE = "http://fairbydesign.nl/ontology/"

EXPORTED_TYPES: frozenset[str] = frozenset(_JERM)
"""Entity type names that :func:`to_fair_data_station_rdf` actually emits.

Any node whose ``entity_type`` is not in this set is skipped during export, so
callers (e.g. the ``/seek`` page's "Will emit" preview) can filter to it instead
of counting every node and overstating what the download contains.
"""


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-") or "x"


def _emit_property_definition(
    graph: Graph, iri: str, name: str, spec: FieldSpec
) -> None:
    """Emit one ``rdf:Property`` definition SEEK turns into an EMT attribute.

    ``iri`` comes from :func:`~metaseed.seek.naming.property_iris`, the IRI
    provisioning registered, and ``rdfs:label`` gives SEEK the field's name.
    """
    prop = URIRef(iri)
    graph.add((prop, RDF.type, RDF.Property))
    graph.add((prop, RDFS.label, Literal(name)))
    if spec.description:
        graph.add((prop, SCHEMA.description, Literal(spec.description)))
    pattern = spec.constraints.pattern if spec.constraints else None
    if pattern:
        graph.add((prop, SCHEMA.valuePattern, Literal(pattern)))
    graph.add((prop, SCHEMA.valueRequired, Literal(spec.required)))


def to_fair_data_station_model_rdf(profile: ProfileSpec) -> str:
    """Render a profile's field *definitions* as FAIR Data Station Turtle (no data).

    Unlike :func:`to_fair_data_station_rdf` (which defines only the fields a
    dataset actually populated), this emits a property definition for **every**
    non-core field in the profile. A SEEK admin feeds it to the admin "Extended
    Metadata Types → create from FAIR Data Station TTL" flow to define the custom
    metadata the JSON:API cannot create — the model half of the hybrid flow.

    SEEK does not build a type from property definitions alone: its importer
    walks the ``jerm:Investigation`` / ``jerm:Study`` / ``jerm:Assay`` instances
    and derives one Extended Metadata Type per level from the annotations those
    instances carry. A definitions-only file answered "no new Extended Metadata
    Types". So beside the definitions this emits one skeleton instance per ISA
    level, chained by ``jerm:hasPart``, each carrying a placeholder value for
    every non-core field of every entity at that level. The file is padded to
    8 KB, which SEEK 1.18 needs to read an upload at all.

    A field name reused across entities resolves to one global
    ``schema:<field>`` definition, the first entity's.
    """
    graph = Graph()
    graph.bind("jerm", JERM)
    graph.bind("schema", SCHEMA)
    graph.bind("fair", FAIR)
    seen: set[str] = set()
    iris = property_iris(profile)
    for entity in profile.entities.values():
        for field in entity.fields:
            if not is_seek_attribute(field) or field.name in seen:
                continue
            seen.add(field.name)
            _emit_property_definition(graph, iris[field.name], field.name, field)
    _emit_skeleton_instances(graph, profile)
    serialized: str = graph.serialize(format="turtle")
    return _padded_for_seek_upload(serialized)


#: Ruby's IO write buffer. SEEK 1.18 writes an uploaded model TTL to a Tempfile
#: and reads it back by path without flushing; a write this long goes straight
#: to disk, a shorter one stays in the buffer and the file reads as empty.
_SEEK_UPLOAD_MIN_BYTES = 8192

_PADDING_NOTE = (
    "# Padding: SEEK 1.18 reads an uploaded model file before flushing it, so a "
    "file under 8 KB arrives empty (create_from_fair_ds_ttl). This comment "
    "changes nothing in the graph.\n"
)


def _padded_for_seek_upload(turtle: str) -> str:
    """``turtle`` ending in a comment that brings it to at least 8 KB."""
    shortfall = _SEEK_UPLOAD_MIN_BYTES - len(turtle.encode())
    if shortfall <= 0:
        return turtle
    filler = max(shortfall - len(_PADDING_NOTE) - 3, 0)
    return f"{turtle}{_PADDING_NOTE}# {'.' * filler}\n"


#: The ISA levels SEEK derives Extended Metadata Types for, top down.
# SEEK's FAIR-DS reader walks the hierarchy positionally --
# Investigation -> Study -> ObservationUnit -> Sample -> Assay -- and reaches an
# Assay only through ``observation_units -> samples -> assays``. The model
# skeleton chains all five so SEEK can navigate to the Assay level; a level no
# profile entity fills is emitted empty, keeping the chain intact without adding
# an Extended Metadata Type (an empty level carries no non-core predicates).
_EXTENDED_METADATA_LEVELS = (
    "Investigation",
    "Study",
    "ObservationUnit",
    "Sample",
    "Assay",
)


def _emit_skeleton_instances(graph: Graph, profile: ProfileSpec) -> None:
    """Emit one placeholder instance per ISA level, chained by ``jerm:hasPart``.

    Each level carries the non-core fields of every entity whose JERM class is
    that level, each name once: SEEK builds one type per level from the
    predicates of every node of it (``query_all_annotations``), and the sync
    fills that type for each such entity, so a second Assay entity's fields
    need attributes there too (#521). A level no entity fills is still emitted,
    empty, so the chain SEEK walks positionally stays intact.
    """
    by_level = _level_field_names(profile)
    iris = property_iris(profile)

    parent: URIRef | None = None
    path = ""
    for level in _EXTENDED_METADATA_LEVELS:
        prefix = _ROLE_PREFIX[level]
        path = f"{path}/{prefix}_template" if path else f"{prefix}_template"
        uri = URIRef(_BASE + path)
        identity = f"{profile.name}-{level.lower()}-template"
        graph.add((uri, RDF.type, JERM[level]))
        graph.add((uri, SCHEMA.identifier, Literal(identity)))
        graph.add((uri, SCHEMA.title, Literal(identity)))
        graph.add((uri, SCHEMA.name, Literal(identity)))
        # SEEK titles an Extended Metadata Type "FDS <Level> - <packageName>",
        # falling back to a random UUID when packageName is absent. Name it for
        # the model so the title reads e.g. "FDS Study - cropxr-phenotyping 1.2"
        # and stays stable across re-uploads instead of a fresh UUID each time.
        graph.add(
            (
                uri,
                FAIR.packageName,
                Literal(fair_ds_package_name(profile.name, profile.version)),
            )
        )
        if parent is not None:
            graph.add((parent, JERM.hasPart, uri))
        for name in by_level.get(level, []):
            graph.add((uri, URIRef(iris[name]), Literal("")))
        parent = uri


def _level_field_names(profile: ProfileSpec) -> dict[str, list[str]]:
    """ISA level -> the SEEK fields of every entity of that level, each name once.

    A name two entities of one level share is one attribute of the level's type.
    """
    by_level: dict[str, list[str]] = {}
    for name, entity in profile.entities.items():
        role = entity.seek.role if entity.seek else None
        level = entity_jerm_class(name, role, entity.ontology_term)
        if level not in _EXTENDED_METADATA_LEVELS:
            continue
        names = by_level.setdefault(level, [])
        for field in entity.fields:
            if is_seek_attribute(field) and field.name not in names:
                names.append(field.name)
    return by_level


def level_property_iris(profile: ProfileSpec) -> dict[str, frozenset[str]]:
    """ISA level -> the property IRIs the model .ttl gives that level's type.

    SEEK builds a type from them, one attribute each with the IRI as its PID,
    and identifies the type by those PIDs (#607): a type of the level with
    exactly these PIDs is the one SEEK reuses for the profile's file.
    A level with no field is left out.
    """
    iris = property_iris(profile)
    return {
        level: frozenset(iris[name] for name in names)
        for level, names in _level_field_names(profile).items()
        if names
    }


# Default id-prefix per JERM role (for readable URIs).
_ROLE_PREFIX = {
    "Investigation": "inv",
    "Study": "stu",
    "ObservationUnit": "obs",
    "Assay": "assay",
    "Sample": "sample",
}


def _profile_index(
    client: MetaseedClient,
) -> tuple[dict[str, dict[str, FieldSpec]], dict[str, str]]:
    """Return (entity -> {field name -> spec}, entity -> SEEK role) for the profile.

    The role comes from the entity's ``seek.role`` when the profile declares one,
    letting a profile pick the emitted ``jerm:`` class instead of the built-in
    name map. Note it overrides the ``rdf:type`` only — nodes keep their position
    in the tree, which is what SEEK's positional reader actually consumes (see the
    module docstring), so declaring ``role=ObservationUnit`` re-types but does not
    itself insert an ObservationUnit level.
    """
    profile = client.profile_spec
    fields = {
        name: {f.name: f for f in entity.fields}
        for name, entity in profile.entities.items()
    }
    # An explicit seek.role wins; failing that, the class the entity's own
    # annotation names. Resolved once here rather than at each call site, so
    # everything reading ``roles`` sees the annotation too — the map held only
    # hand-set roles, which is why a profile faithfully derived from JERM
    # exported almost nothing (#234).
    roles: dict[str, str] = {}
    for name, entity in profile.entities.items():
        role = entity.seek.role if entity.seek else None
        resolved = role or role_from_annotation(entity.ontology_term)
        if resolved:
            roles[name] = resolved

    skipped = unmapped_entities(profile)
    if skipped:
        # Said out loud: the export does not fail for these, it simply produces
        # less than its author expects, which is the whole complaint in #234.
        logger.warning(
            "SEEK export maps no JERM class for %s; %s will not be exported. "
            "Give each a seek.role, or annotate it with the class it represents.",
            ", ".join(skipped),
            "they" if len(skipped) > 1 else "it",
        )

    return fields, roles


def exportable_entity_types(client: MetaseedClient) -> frozenset[str]:
    """Entity type names the FDS export will emit for ``client``'s profile.

    The built-in JERM-mapped names (:data:`EXPORTED_TYPES`) plus any entity the
    profile maps via ``seek.role``. The ``/seek`` preview uses this (rather than
    the static :data:`EXPORTED_TYPES`) so a custom profile that makes a
    non-JERM-named entity exportable purely through a role is still counted and
    downloadable, matching what :func:`to_fair_data_station_rdf` actually emits.
    """
    _fields, roles = _profile_index(client)
    return EXPORTED_TYPES | frozenset(roles)


_OWN_KEYS = frozenset({"identifier", "unique_id", "title", "name"})
"""Values every exported instance carries as schema.org properties already."""


class _FairDsExport:
    """One FAIR Data Station rendering of a client's dataset."""

    def __init__(self, client: MetaseedClient) -> None:
        self.client = client
        self.fields, self.roles = _profile_index(client)
        self.profile_entities = client.profile_spec.entities
        self.iris = property_iris(client.profile_spec)
        self.values_by_node = {
            e.get("_node_id"): e for e in client.serialize().get("entities", [])
        }
        self.graph = Graph()
        self.graph.bind("jerm", JERM)
        self.graph.bind("schema", SCHEMA)
        self.graph.bind("fair", FAIR)
        self.used: dict[str, FieldSpec] = {}

    def resolve(self, entity_type: str) -> tuple[str, str] | None:
        """(JERM class, URI prefix) for an entity type — profile role wins."""
        role = self.roles.get(entity_type)
        if role:
            return role, _ROLE_PREFIX.get(role, _slug(role).lower())
        return _JERM.get(entity_type)

    def identity(self, node: Any) -> str:
        """The entity's own identifier, from its data — not the display label.

        ``node.label`` is the value of the entity's *first* spec field, which is
        the identifier only for some entities (e.g. Study's is ``study_id``), so
        it would collide sample siblings onto one URI. Use the real id field.
        """
        data = self.values_by_node.get(node.id, {})
        # The spec says which field identifies the entity; prefer it. Guessing at
        # conventional names alone falls through to the internal node id for a
        # profile that keys its Sample on e.g. ``sample_name``, which then leaks
        # an opaque, run-specific string into the exported URIs and titles.
        for name, spec in self.fields.get(node.entity_type, {}).items():
            if getattr(spec, "is_identifier", False) and data.get(name):
                return str(data[name])
        return str(
            data.get("identifier")
            or data.get("unique_id")
            or data.get("name")
            or node.id
        )

    def observation_unit(
        self, node: Any, parent_path: str, parent_uri: URIRef
    ) -> tuple[str, URIRef]:
        """An ObservationUnit for a Sample placed directly under a Study.

        SEEK reads the ISA hierarchy positionally, so a Study's children are
        ObservationUnits whatever their rdf:type says. A Sample placed directly
        under a Study -- or under an unmapped entity that is -- is therefore
        read as an empty ObservationUnit and never arrives. Profiles do not
        model that level (the observation unit is carried by the sample), so
        one is synthesised per sample.

        Returns:
            The path and URI the Sample is placed under.
        """
        identity = self.identity(node)
        path = f"{parent_path}/obs_{_slug(identity)}"
        ou_uri = URIRef(_BASE + path)
        self.graph.add((ou_uri, RDF.type, PPEO.observation_unit))
        self.graph.add((ou_uri, SCHEMA.identifier, Literal(identity)))
        self.graph.add((ou_uri, SCHEMA.title, Literal(identity)))
        self.graph.add((ou_uri, SCHEMA.name, Literal(identity)))
        self.graph.add((parent_uri, JERM.hasPart, ou_uri))
        return path, ou_uri

    def add_values(self, node: Any, uri: URIRef, identity: str) -> None:
        """Emit the instance's title, name, description and field values."""
        data = self.values_by_node.get(node.id, {})
        # SEEK derives a resource's (required) title/name from schema:title /
        # schema:name, not schema:identifier. Emit both for every instance,
        # falling back to the identity when the entity has no title/name field,
        # so identifier-keyed entities (e.g. a MIAPPE Sample) still import.
        entity = self.profile_entities.get(node.entity_type)
        title_value = title_of(entity, data) or identity
        self.graph.add((uri, SCHEMA.title, Literal(title_value)))
        self.graph.add((uri, SCHEMA.name, Literal(data.get("name") or title_value)))
        entity_fields = self.fields.get(node.entity_type, {})
        if entity is not None:
            data = export_values(entity.fields, data)
        for key, value in data.items():
            if key.startswith("_") or key in _OWN_KEYS:
                continue
            if value in (None, "", [], {}) or not isinstance(
                value, (str, int, float, bool)
            ):
                continue
            if key == "description":
                self.graph.add((uri, SCHEMA.description, Literal(value)))
                continue
            # The IRI provisioning registered: SEEK matches an imported
            # sample to its attribute by it.
            iri = self.iris.get(key) or namespace_iri(self.client.profile_spec, key)
            self.graph.add((uri, URIRef(iri), Literal(value)))
            if key in entity_fields:
                self.used[key] = entity_fields[key]

    def walk(
        self,
        node: Any,
        parent_path: str,
        parent_uri: URIRef | None = None,
        parent_class: str | None = None,
    ) -> None:
        """Emit ``node`` and its descendants beneath ``parent_path``.

        An entity with no JERM class is not exported, but it does not take its
        descendants with it: they are emitted against the nearest mapped
        ancestor instead. Dropping a whole subtree because one level in the
        middle has no mapping loses content silently — ``unmapped_entities``
        warns about the unmapped entity, never about what hung beneath it.
        ``parent_class`` is that nearest mapped ancestor's JERM class.
        """
        mapping = self.resolve(node.entity_type)
        if mapping is None:
            for child in node.children:
                self.walk(child, parent_path, parent_uri, parent_class)
            return
        jerm_class, prefix = mapping
        identity = self.identity(node)
        if parent_class == "Study" and jerm_class == "Sample" and parent_uri:
            parent_path, parent_uri = self.observation_unit(
                node, parent_path, parent_uri
            )
        seg = f"{prefix}_{_slug(identity)}"
        path = f"{parent_path}/{seg}" if parent_path else seg
        uri = URIRef(_BASE + path)
        if parent_uri is not None:
            # Added here rather than by the caller so a node surfaced from
            # under an unmapped parent is attached too.
            self.graph.add((parent_uri, JERM.hasPart, uri))
        self.graph.add((uri, RDF.type, JERM[jerm_class]))
        self.graph.add((uri, SCHEMA.identifier, Literal(identity)))
        self.add_values(node, uri, identity)
        for child in node.children:
            self.walk(child, path, uri, jerm_class)

    def turtle(self) -> str:
        """Walk the dataset and serialize the graph, property definitions included."""
        for root in self.client.get_tree():
            self.walk(root, "")
        # Property definitions -> SEEK builds Extended Metadata attributes from these.
        for name, spec in self.used.items():
            _emit_property_definition(self.graph, self.iris[name], name, spec)
        serialized: str = self.graph.serialize(format="turtle")
        return serialized


def to_fair_data_station_rdf(client: MetaseedClient) -> str:
    """Render a metaseed ISA dataset as FAIR Data Station Turtle RDF.

    Args:
        client: A MetaseedClient holding an ISA-style dataset (Investigation at
            the root). An entity is emitted when it resolves to a JERM class —
            either via a profile-declared SEEK role or the default
            :data:`_JERM` mapping (the profile role takes precedence).

    Returns:
        A Turtle string SEEK's "Import from FAIR Data Station" accepts.
    """
    return _FairDsExport(client).turtle()
