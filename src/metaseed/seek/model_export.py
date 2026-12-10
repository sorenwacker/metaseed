"""A profile's whole SEEK model as definition files (#521).

The ISA Templates alone do not let an instance hold a profile's data: the
Investigation, Study and Assay fields go into Extended Metadata Types, a prefix
group into a nested type, and their closed vocabularies must exist before the
types that use them. :func:`model_files` writes all of them in the definition
format deploy tools read (one template or type per file, references by name),
so one export installs on any instance. The layout and naming rules are in
``docs/guides/seek-export.md``, *Export the whole model*.

The fields a type holds are the ones the sync fills
(:func:`metaseed.seek.metadata.extended_metadata_for`): SEEK attributes that
are not the record's own, a prefixed field in the nested type under its name
without the prefix.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from metaseed.seek.attribute_types import attribute_type_title, is_cv_field
from metaseed.seek.provision import vocabulary_title
from metaseed.seek.roles import SEEK_RECORD_ATTRIBUTES, entity_jerm_class
from metaseed.seek.template_rules import template_problems
from metaseed.seek.templates import templates_by_entity
from metaseed.seek.values import is_seek_attribute

if TYPE_CHECKING:
    from metaseed.specs.schema import EntityDefSpec, FieldSpec, ProfileSpec

LINKED_TYPE = "Linked Extended Metadata"
VOCABULARIES_FILE = "controlled_vocabularies/vocabularies.json"
_METADATA_LEVELS = ("Investigation", "Study", "Assay")


class ModelExportError(ValueError):
    """The profile cannot be written as one consistent SEEK model."""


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


class _Vocabularies:
    """The vocabularies the model names, checked to agree on their terms."""

    def __init__(self) -> None:
        self.terms: dict[str, list[str]] = {}

    def name(self, profile: ProfileSpec, entity: str, field: FieldSpec) -> str:
        title = field.seek_controlled_vocab or vocabulary_title(profile, entity, field)
        terms = (
            [str(t) for t in (field.constraints.enum or [])]
            if field.constraints
            else []
        )
        known = self.terms.setdefault(title, terms)
        if known != terms:
            raise ModelExportError(
                f"vocabulary {title!r} is named by fields with different terms; "
                f"{entity}.{field.name} lists {terms}, another field {known}"
            )
        return title


def _attribute(
    profile: ProfileSpec,
    entity: str,
    field: FieldSpec,
    title: str,
    vocabularies: _Vocabularies,
) -> dict[str, Any]:
    # The SEEK attribute type a field declares wins, as on a template column.
    seek_type = field.seek_attribute_type or attribute_type_title(field)
    attribute: dict[str, Any] = {"title": title, "type": seek_type}
    if field.label:
        attribute["label"] = field.label
    if field.description:
        attribute["description"] = field.description
    if is_cv_field(field):
        attribute["cv"] = vocabularies.name(profile, entity, field)
    attribute["required"] = bool(field.required)
    return attribute


def _nested_title(link: str) -> str:
    """The nested type a link attribute names: ``location_m`` links ``location``."""
    return link.removesuffix("_m")


def _extended_metadata(
    profile: ProfileSpec, vocabularies: _Vocabularies
) -> dict[str, dict[str, Any]]:
    """The types and nested types, keyed by their path in the layout."""
    types: dict[str, dict[str, Any]] = {}
    nested: dict[str, dict[str, Any]] = {}
    for name, entity in profile.entities.items():
        config = entity.seek
        if config is None or not config.extended_metadata:
            continue
        level = _metadata_level(name, entity)
        if level is None:
            continue
        groups = config.extended_metadata_groups or {}
        attributes: list[dict[str, Any]] = []
        group_attributes: dict[str, list[dict[str, Any]]] = {}
        for field in _metadata_fields(name, entity):
            prefix = next((p for p in groups if field.name.startswith(p + "_")), None)
            if prefix is None:
                attributes.append(
                    _attribute(profile, name, field, field.name, vocabularies)
                )
                continue
            link = groups[prefix]
            if link not in group_attributes:
                group_attributes[link] = []
                attributes.append(
                    {"title": link, "type": LINKED_TYPE, "required": False}
                )
            inner = field.name[len(prefix) + 1 :]
            group_attributes[link].append(
                _attribute(profile, name, field, inner, vocabularies)
            )
        for link, inner_attributes in group_attributes.items():
            title = _nested_title(link)
            document = {
                "title": title,
                "supported_type": "ExtendedMetadata",
                "enabled": True,
                "attributes": inner_attributes,
            }
            if nested.setdefault(title, document) != document:
                raise ModelExportError(
                    f"nested type {title!r} is filled with different fields by "
                    f"two entities; {name} is one of them"
                )
        types[f"extended_metadata/{_slug(config.extended_metadata)}.json"] = {
            "title": config.extended_metadata,
            "supported_type": level,
            "enabled": True,
            "attributes": attributes,
        }
    for title, document in nested.items():
        types[f"extended_metadata/nested_{_slug(title)}.json"] = document
    return types


def _vocabulary_carrier(
    profile: ProfileSpec, terms: dict[str, list[str]]
) -> dict[str, Any]:
    """The vocabularies as the columns of one template, which deploy tools create."""
    base = (profile.seek.template_group if profile.seek else None) or profile.name
    return {
        "data": [
            {
                "metadata": {
                    "name": f"{profile.name} vocabularies ({profile.version})",
                    "group": f"{base}-vocabularies-{profile.version}",
                    "group_order": 1,
                    "temporary_name": f"1_{profile.name}_vocabularies",
                    "version": profile.version,
                    "organism": "any",
                    "level": "study source",
                },
                "data": [
                    {
                        "name": title,
                        "dataType": "Controlled Vocabulary",
                        "CVList": list(values),
                        "isaTag": "source_characteristic",
                        "required": False,
                    }
                    for title, values in terms.items()
                ],
            }
        ]
    }


def _sample_templates(profile: ProfileSpec) -> dict[str, dict[str, Any]]:
    """One file per ISA Template, each column naming its vocabulary by ``cv``."""
    files: dict[str, dict[str, Any]] = {}
    for name, template in templates_by_entity(profile):
        entity = profile.entities.get(name) if name else None
        vocabularies = {
            f.name: f.seek_controlled_vocab
            for f in (entity.fields if entity else [])
            if f.seek_controlled_vocab
        }
        for column in template["data"]:
            vocabulary = vocabularies.get(column["name"])
            if vocabulary and vocabulary != column["name"]:
                column["cv"] = vocabulary
        files[f"sample_templates/{_slug(template['metadata']['name'])}.json"] = {
            "data": [template]
        }
    return files


def model_files(profile: ProfileSpec) -> dict[str, dict[str, Any]]:
    """Every definition file of the profile's SEEK model, keyed by layout path.

    Raises:
        ModelExportError: When the templates break a SEEK rule, or two fields
            give one vocabulary or nested type different contents.
    """
    problems = template_problems(profile)
    if problems:
        raise ModelExportError(
            f"{len(problems)} SEEK rule(s) broken: " + "; ".join(map(str, problems))
        )
    vocabularies = _Vocabularies()
    types = _extended_metadata(profile, vocabularies)
    files = _sample_templates(profile)
    if vocabularies.terms:
        files[VOCABULARIES_FILE] = _vocabulary_carrier(profile, vocabularies.terms)
    files.update(types)
    return files
