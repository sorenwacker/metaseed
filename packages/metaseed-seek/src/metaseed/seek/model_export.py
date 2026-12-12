"""A profile's Extended Metadata Types, as files an administrator uploads (#521).

A Study or Assay entity that names a type sends its fields to SEEK as that
Extended Metadata Type; a prefix group of its fields fills a nested type. Only an
administrator can create these types, by uploading one JSON file per type, and
SEEK requires the file to name every vocabulary and every nested type by its id
on that instance. So the files are built against the connected instance:
:func:`type_definitions` describes the types with references by name,
:func:`read_instance` finds what the instance already holds, and
:func:`type_states` says per type whether it is installed, ready to upload
(with the file) or waiting for something it references. The rules are in
``docs/guides/seek-export.md``, *Install the Extended Metadata Types*.

The fields a type holds are the ones the sync fills
(:func:`metaseed.seek.metadata.extended_metadata_for`): SEEK attributes that
are not the record's own, a prefixed field in the nested type under its name
without the prefix.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol

from metaseed.seek.attribute_types import (
    attribute_type_title,
    is_cv_field,
    vocabulary_title,
)
from metaseed.seek.roles import (
    SEEK_RECORD_ATTRIBUTES,
    entity_jerm_class,
    fair_ds_extended_metadata_title,
)
from metaseed.seek.values import is_seek_attribute

if TYPE_CHECKING:
    from metaseed.specs.schema import EntityDefSpec, FieldSpec, ProfileSpec

LINKED_TYPE = "Linked Extended Metadata"
NESTED_SUPPORTED_TYPE = "ExtendedMetadata"
_METADATA_LEVELS = ("Investigation", "Study", "Assay")


class ModelExportError(ValueError):
    """The profile's types cannot be described consistently."""


class InstanceReader(Protocol):
    """The reads of a SEEK instance the type files are built from."""

    def extended_metadata_type_details(self) -> list[dict[str, Any]]:
        """Every type, nested ones included, with its attributes."""
        ...

    def controlled_vocab_ids_by_title(self) -> dict[str, list[str]]:
        """Vocabulary title -> the ids of the vocabularies of that title."""
        ...

    def controlled_vocab_terms(self, vocabulary_id: str) -> list[str]:
        """A vocabulary's term labels, in order."""
        ...


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _metadata_level(name: str, entity: EntityDefSpec) -> str | None:
    """Investigation, Study or Assay when the entity is one of those records."""
    role = entity.seek.role if entity.seek else None
    level = entity_jerm_class(name, role, entity.ontology_term)
    return level if level in _METADATA_LEVELS else None


def _metadata_fields(name: str, entity: EntityDefSpec) -> list[FieldSpec]:
    """The entity's fields an Extended Metadata Type holds, in declared order."""
    level = _metadata_level(name, entity)
    if level is None:
        return []
    record = SEEK_RECORD_ATTRIBUTES.get(level, frozenset())
    return [f for f in entity.fields if is_seek_attribute(f) and f.name not in record]


def entities_without_type(profile: ProfileSpec) -> list[str]:
    """Investigation, Study and Assay entities with fields but no type named.

    The sync fills no Extended Metadata for them, so their field values reach
    SEEK only in the ISA-JSON export.
    """
    return [
        name
        for name, entity in profile.entities.items()
        if _metadata_fields(name, entity)
        and not (entity.seek and entity.seek.extended_metadata)
    ]


@dataclass(frozen=True)
class TypeDefinition:
    """One Extended Metadata Type, its references named rather than numbered.

    An attribute carries ``cv`` (a vocabulary title) or ``link`` (a nested type
    title) where SEEK's file needs an ``ID``.
    """

    title: str
    supported_type: str
    attributes: tuple[dict[str, Any], ...]
    vocabulary_terms: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def nested(self) -> bool:
        """Whether the type is a nested one, linked from another type."""
        return self.supported_type == NESTED_SUPPORTED_TYPE

    @property
    def upload_round(self) -> int:
        """The upload round the type's file belongs to (#528).

        A type that links a nested type names it by its id on the instance, so
        its file exists only after the nested type is installed: round 2. A
        nested type links none, so every other type is round 1.
        """
        return 2 if any("link" in a for a in self.attributes) else 1

    @property
    def filename(self) -> str:
        """The name the type's file is saved under, its upload round first.

        The round leads the name so a set of files handed to an administrator
        sorts in the order it must be uploaded.
        """
        prefix = "nested_" if self.nested else ""
        return f"{self.upload_round}-{prefix}{_slug(self.title)}.json"


class _Vocabularies:
    """The vocabularies the types name, checked to agree on their terms."""

    def __init__(self) -> None:
        self.terms: dict[str, tuple[str, ...]] = {}
        self.fields: dict[str, FieldSpec] = {}

    def name(self, profile: ProfileSpec, entity: str, spec: FieldSpec) -> str:
        title = spec.seek_controlled_vocab or vocabulary_title(profile, entity, spec)
        enum = spec.constraints.enum if spec.constraints else None
        terms = tuple(str(t) for t in enum or ())
        known = self.terms.setdefault(title, terms)
        self.fields.setdefault(title, spec)
        if known != terms:
            raise ModelExportError(
                f"vocabulary {title!r} is named by fields with different terms; "
                f"{entity}.{spec.name} lists {list(terms)}, another field {list(known)}"
            )
        return title


def _attribute(
    profile: ProfileSpec,
    entity: str,
    spec: FieldSpec,
    title: str,
    vocabularies: _Vocabularies,
) -> dict[str, Any]:
    # The SEEK attribute type a field declares wins, as on a template column.
    seek_type = spec.seek_attribute_type or attribute_type_title(spec)
    attribute: dict[str, Any] = {"title": title, "type": seek_type}
    if spec.label:
        attribute["label"] = spec.label
    if spec.description:
        attribute["description"] = spec.description
    if is_cv_field(spec):
        attribute["cv"] = vocabularies.name(profile, entity, spec)
    attribute["required"] = bool(spec.required)
    return attribute


def _nested_title(link: str) -> str:
    """The nested type a link attribute names: ``location_m`` links ``location``."""
    return link.removesuffix("_m")


def _definitions(
    profile: ProfileSpec,
) -> tuple[list[TypeDefinition], _Vocabularies]:
    vocabularies = _Vocabularies()
    types: list[tuple[str, str, list[dict[str, Any]]]] = []
    nested: dict[str, list[dict[str, Any]]] = {}
    for name, entity in profile.entities.items():
        config = entity.seek
        level = _metadata_level(name, entity)
        if config is None or not config.extended_metadata or level is None:
            continue
        groups = config.extended_metadata_groups or {}
        attributes: list[dict[str, Any]] = []
        grouped: dict[str, list[dict[str, Any]]] = {}
        for spec in _metadata_fields(name, entity):
            prefix = next((p for p in groups if spec.name.startswith(p + "_")), None)
            if prefix is None:
                attributes.append(
                    _attribute(profile, name, spec, spec.name, vocabularies)
                )
                continue
            link = groups[prefix]
            if link not in grouped:
                grouped[link] = []
                attributes.append(
                    {
                        "title": link,
                        "type": LINKED_TYPE,
                        "link": _nested_title(link),
                        "required": False,
                    }
                )
            inner = spec.name[len(prefix) + 1 :]
            grouped[link].append(_attribute(profile, name, spec, inner, vocabularies))
        for link, inner_attributes in grouped.items():
            title = _nested_title(link)
            if nested.setdefault(title, inner_attributes) != inner_attributes:
                raise ModelExportError(
                    f"nested type {title!r} is filled with different fields by "
                    f"two entities; {name} is one of them"
                )
        types.append((config.extended_metadata, level, attributes))

    def definition(
        title: str, kind: str, attributes: list[dict[str, Any]]
    ) -> TypeDefinition:
        used = {a["cv"] for a in attributes if "cv" in a}
        terms = {t: vocabularies.terms[t] for t in sorted(used)}
        return TypeDefinition(title, kind, tuple(attributes), terms)

    ordered = [definition(t, NESTED_SUPPORTED_TYPE, a) for t, a in nested.items()]
    ordered += [definition(t, kind, a) for t, kind, a in types]
    return ordered, vocabularies


def type_definitions(profile: ProfileSpec) -> list[TypeDefinition]:
    """The profile's types, nested types first, in the order they can be installed.

    Raises:
        ModelExportError: When two fields give one vocabulary different terms,
            or two entities fill one nested type differently.
    """
    return _definitions(profile)[0]


def metadata_vocabularies(profile: ProfileSpec) -> dict[str, list[str]]:
    """The vocabularies the types use, title -> terms."""
    return {t: list(terms) for t, terms in _definitions(profile)[1].terms.items()}


def metadata_vocabulary_fields(profile: ProfileSpec) -> dict[str, FieldSpec]:
    """The vocabularies the types use, title -> the first field naming it."""
    return dict(_definitions(profile)[1].fields)


@dataclass
class Instance:
    """What a SEEK instance holds that the type files refer to."""

    types: list[dict[str, Any]]
    vocabulary_ids: dict[str, str]
    """Vocabulary title -> id of the newest one of that title with the same terms."""
    vocabularies_with_other_terms: set[str] = field(default_factory=set)


def same_terms(held: Iterable[str], wanted: Iterable[str]) -> bool:
    """Whether a vocabulary holds the wanted terms; order only orders SEEK's display."""
    held, wanted = list(held), list(wanted)
    return len(held) == len(wanted) and set(held) == set(wanted)


def read_instance(
    client: InstanceReader, definitions: list[TypeDefinition]
) -> Instance:
    """Read the types and the wanted vocabularies of the connected instance."""
    wanted: dict[str, tuple[str, ...]] = {}
    for definition in definitions:
        wanted.update(definition.vocabulary_terms)
    ids_by_title = client.controlled_vocab_ids_by_title()
    found: dict[str, str] = {}
    other_terms: set[str] = set()
    for title, terms in wanted.items():
        candidates = sorted(ids_by_title.get(title, []), key=int, reverse=True)
        match = next(
            (
                i
                for i in candidates
                if same_terms(client.controlled_vocab_terms(i), terms)
            ),
            None,
        )
        if match is not None:
            found[title] = match
        elif candidates:
            other_terms.add(title)
    return Instance(client.extended_metadata_type_details(), found, other_terms)


@dataclass
class TypeState:
    """Whether a type is installed, ready to upload, or waiting."""

    definition: TypeDefinition
    state: str
    type_id: str | None = None
    waiting_for: list[str] = field(default_factory=list)
    document: dict[str, Any] | None = None
    # Ids of the instance's types of this title whose attributes are not the
    # profile's: not used, named so the admin can tell them apart (#527).
    differing_ids: list[str] = field(default_factory=list)


def _signature(attributes: list[dict[str, Any]]) -> list[tuple[str, ...]]:
    return sorted(
        (
            str(a["title"]),
            str(a["type"]),
            str(a.get("vocabulary_id") or ""),
            str(a.get("linked_id") or ""),
        )
        for a in attributes
    )


def _document_signature(document: dict[str, Any]) -> list[tuple[str, ...]]:
    rows = []
    for a in document["attributes"]:
        reference = str(a.get("ID", ""))
        linked = a["type"].startswith(LINKED_TYPE)
        rows.append(
            {
                "title": a["title"],
                "type": a["type"],
                "vocabulary_id": "" if linked else reference,
                "linked_id": reference if linked else "",
            }
        )
    return _signature(rows)


def _resolve(
    definition: TypeDefinition, instance: Instance, nested_ids: Mapping[str, str]
) -> tuple[dict[str, Any] | None, list[str]]:
    """The upload file with ids filled in, or None and what is missing."""
    missing: list[str] = []
    attributes: list[dict[str, Any]] = []
    for attribute in definition.attributes:
        out = {k: v for k, v in attribute.items() if k not in ("cv", "link")}
        if "cv" in attribute:
            vocabulary_id = instance.vocabulary_ids.get(attribute["cv"])
            if vocabulary_id is None:
                missing.append(f"vocabulary {attribute['cv']}")
            else:
                out["ID"] = int(vocabulary_id)
        if "link" in attribute:
            nested_id = nested_ids.get(attribute["link"])
            if nested_id is None:
                missing.append(f"nested type {attribute['link']}")
            else:
                out["ID"] = int(nested_id)
        attributes.append(out)
    missing = list(dict.fromkeys(missing))
    if missing:
        return None, missing
    document = {
        "title": definition.title,
        "supported_type": definition.supported_type,
        "enabled": True,
        "attributes": attributes,
    }
    return document, []


def _same_titled(
    definition: TypeDefinition, instance: Instance
) -> list[dict[str, Any]]:
    return [
        t
        for t in instance.types
        if t["title"] == definition.title
        and t["supported_type"] == definition.supported_type
    ]


def _installed_id(
    definition: TypeDefinition, document: dict[str, Any] | None, instance: Instance
) -> str | None:
    """The id of the instance's type that is this one, if any.

    Found by title and the same attributes, the linked nested types included:
    SEEK accepts several types of one title, and several model versions leave
    types of one title with different contents (#527). Of several that match,
    the newest.
    """
    if document is None:
        return None
    wanted = _document_signature(document)
    matching = [
        t
        for t in _same_titled(definition, instance)
        if _signature(t["attributes"]) == wanted
    ]
    if not matching:
        return None
    return str(max(int(t["id"]) for t in matching))


def type_states(
    definitions: list[TypeDefinition], instance: Instance
) -> list[TypeState]:
    """Each type's state on the instance, with the upload file when it is ready."""
    nested_ids: dict[str, str] = {}
    states: list[TypeState] = []
    for definition in definitions:
        document, missing = _resolve(definition, instance, nested_ids)
        type_id = _installed_id(definition, document, instance)
        differing = sorted(
            (
                str(t["id"])
                for t in _same_titled(definition, instance)
                if str(t["id"]) != type_id
            ),
            key=int,
        )
        if type_id is not None:
            if definition.nested:
                nested_ids[definition.title] = type_id
            states.append(
                TypeState(definition, "installed", type_id, differing_ids=differing)
            )
        elif document is not None:
            states.append(
                TypeState(
                    definition, "ready", document=document, differing_ids=differing
                )
            )
        else:
            missing = [
                f"{m} (the instance's has other terms)"
                if m.removeprefix("vocabulary ")
                in instance.vocabularies_with_other_terms
                else m
                for m in missing
            ]
            states.append(
                TypeState(
                    definition, "waiting", waiting_for=missing, differing_ids=differing
                )
            )
    return states


@dataclass(frozen=True)
class FairDataStationType:
    """A flat type SEEK built from a FAIR Data Station file, which the sync fills.

    ``found_by`` is ``"attributes"`` when the type's attribute PIDs are exactly
    those the profile's model .ttl gives its level, whatever its title (#607),
    and ``"title"`` when only its title is the profile's (#529).
    """

    level: str
    title: str
    type_id: str
    found_by: str


def fair_data_station_types(
    profile: ProfileSpec, instance: Instance
) -> list[FairDataStationType]:
    """The FAIR Data Station type the sync fills for each level, if any.

    Uploading the model .ttl makes SEEK build one flat type per ISA level,
    titled ``FDS <Level> - <profile> <version>``, unless a type of that level
    with the same attribute PIDs is installed: SEEK then reuses that one, under
    its own title, and creates none (#607). So a type is found the way SEEK
    finds it, by an enabled type of the level whose PIDs are exactly the
    level's; of several, the one of the profile's title, else the newest.
    Where none has those PIDs, a type of the profile's title is used, as one
    uploaded from an earlier version of the file. Only the levels of entities
    that name a type are looked up: the sync falls back to these types for
    such an entity when no type of its own title is installed
    (:func:`metaseed.seek.metadata.extended_metadata_for`).

    Args:
        profile: The profile whose types the instance may hold.
        instance: What :func:`read_instance` read from the connected SEEK.

    Returns:
        One type per level found, top level first.
    """
    from metaseed.seek.fairds import level_property_iris

    levels = {
        _metadata_level(name, entity)
        for name, entity in profile.entities.items()
        if entity.seek is not None and entity.seek.extended_metadata
    }
    wanted_pids = level_property_iris(profile)
    found: list[FairDataStationType] = []
    for level in _METADATA_LEVELS:
        if level not in levels:
            continue
        title = fair_ds_extended_metadata_title(level, profile.name, profile.version)
        of_level = sorted(
            (t for t in instance.types if t["supported_type"] == level),
            key=lambda t: int(t["id"]),
        )
        pids = wanted_pids.get(level)
        by_attributes = [
            t
            for t in of_level
            if pids
            and t.get("enabled", True)
            and {a.get("pid") for a in t["attributes"]} == pids
        ]
        if by_attributes:
            chosen = next(
                (t for t in by_attributes if t["title"] == title), by_attributes[-1]
            )
            found.append(
                FairDataStationType(
                    level, chosen["title"], str(chosen["id"]), "attributes"
                )
            )
            continue
        titled = [t for t in of_level if t["title"] == title]
        if titled:
            found.append(
                FairDataStationType(level, title, str(titled[-1]["id"]), "title")
            )
    return found


def matching_type_ids(profile: ProfileSpec, client: InstanceReader) -> dict[str, str]:
    """Study and Assay type title -> the id of the instance's type that matches.

    SEEK keeps several types of one title; the sync fills the one whose
    attributes are the profile's (#527). The FAIR Data Station type found for
    a level (:func:`fair_data_station_types`) is given under the title the sync
    falls back to, ``FDS <Level> - <profile> <version>``, whatever its own
    title. A title with no matching type is left out, and so are the
    profile's own titles when its types cannot be built.
    """
    try:
        definitions = type_definitions(profile)
    except ModelExportError:
        definitions = []
    instance = read_instance(client, definitions)
    # The FAIR Data Station type found for a level goes under the title the
    # sync falls back to, whatever its own title on the instance (#607).
    ids = {
        fair_ds_extended_metadata_title(t.level, profile.name, profile.version): (
            t.type_id
        )
        for t in fair_data_station_types(profile, instance)
    }
    ids.update(
        {
            state.definition.title: state.type_id
            for state in type_states(definitions, instance)
            if state.type_id is not None and not state.definition.nested
        }
    )
    return ids
