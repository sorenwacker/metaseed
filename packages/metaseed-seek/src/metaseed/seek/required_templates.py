"""The ISA Templates a dataset's sync looks up, checked before its first write.

The sync looked a Template up only on reaching the record that needs it, so a
missing one was found after the Investigation and a placeholder Sample Type
had been created (#518). The same lookups are listed here from the dataset
alone, and the placement uses them too, so the check and the sync cannot
disagree about which Template a record needs. See
docs/guides/seek-export.md, *Install the ISA Templates*.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from metaseed.seek.isa_types import (
    entity_level,
    is_template_bound,
    sample_type_attribute_plans,
)
from metaseed.seek.payloads import ASSAY_CLASS_IDS
from metaseed.seek.roles import jerm_class_in_profile
from metaseed.seek.templates import (
    AmbiguousTemplateError,
    declared_data_file_entity,
    find_template_id,
    sample_chain_entities,
    seek_level_for,
    template_titles,
)

if TYPE_CHECKING:
    from metaseed.specs.schema import EntityDefSpec, ProfileSpec


def assay_kind(values: Mapping[str, Any]) -> tuple[int, str | None]:
    """SEEK's assay class id and assay type URI for an Assay record.

    Read from the record's ``assay_class`` (``EXP``, ``MODEL``, ``STREAM``) and
    ``assay_type`` fields, which SEEK requires of every assay. A record without
    them -- a profile older than seek-ready-template 4.0 -- is experimental, of
    SEEK's default type, as every assay was before.
    """
    key = str(values.get("assay_class") or "EXP").upper()
    class_id = ASSAY_CLASS_IDS.get(key, ASSAY_CLASS_IDS["EXP"])
    assay_type = values.get("assay_type")
    return class_id, str(assay_type) if assay_type else None


def lookup_titles(
    profile: ProfileSpec, level: str, entity: EntityDefSpec | None
) -> tuple[str, ...]:
    """The Template titles the sync accepts for one chain level, preferred first."""
    plans = sample_type_attribute_plans(entity, level=level, linked=level != "source")
    return template_titles(profile, seek_level_for(level, plans), entity)


def missing_template_message(title: str) -> str:
    """What the sync reports for a Template no installed Template is titled as."""
    return (
        f"no ISA Template titled {title!r} on this SEEK — download the "
        "profile's ISA Templates from the SEEK page and have an administrator "
        "install them under Server admin → Enable/disable features → Add "
        "default Templates, then push again"
    )


def bound_assay_entities(profile: ProfileSpec, node: Any) -> list[str]:
    """Template-bound assay-level entities with nodes under this Assay, chain order.

    Each becomes its own SEEK Assay: SEEK gives an Assay exactly one Sample
    Type, so a profile Assay holding both a material and a data-file entity is
    two chained SEEK Assays. Empty for an untagged profile.
    """
    present = sorted({child.entity_type for child in node.children})
    ordered: list[str] = []
    for level in ("material", "assay"):
        for name in present:
            entity = profile.entities.get(name)
            if is_template_bound(entity) and entity_level(entity) == level:
                ordered.append(name)
    return ordered


def _chain_entity(profile: ProfileSpec, chain: Sequence[str], level: int) -> Any:
    return profile.entities.get(chain[level]) if level < len(chain) else None


def required_lookups(
    profile: ProfileSpec,
    roles: Mapping[str, str | None],
    roots: Sequence[Any],
    values_by_node: Mapping[str, Mapping[str, Any]],
) -> list[tuple[str, EntityDefSpec | None]]:
    """(chain level, entity) of every Template lookup the sync makes, in walk order.

    A Study needs its Source and Sample Collection Templates; an Assay record
    one per template-bound material or data-file entity under it; with none
    under it, the data-file entity its Assay entity declares, or the generated
    assay Template when it declares none (#544); a STREAM record none.
    """
    chain = sample_chain_entities(profile)
    lookups: list[tuple[str, EntityDefSpec | None]] = []
    stack = list(reversed(roots))
    while stack:
        node = stack.pop()
        jerm = jerm_class_in_profile(profile, node.entity_type, roles)
        if jerm == "Study":
            lookups.append(("source", _chain_entity(profile, chain, 0)))
            lookups.append(("sample_collection", _chain_entity(profile, chain, 1)))
        elif jerm == "Assay":
            values = values_by_node.get(node.id, {})
            if assay_kind(values)[0] != ASSAY_CLASS_IDS["STREAM"]:
                names = bound_assay_entities(profile, node) or declared_for_empty_assay(
                    profile, node
                )
                if not names:
                    lookups.append(("assay", _chain_entity(profile, chain, 2)))
                for name in names:
                    entity = profile.entities[name]
                    lookups.append((entity_level(entity) or "assay", entity))
        stack.extend(reversed(node.children))
    return lookups


def missing_templates(
    profile: ProfileSpec,
    roles: Mapping[str, str | None],
    roots: Sequence[Any],
    values_by_node: Mapping[str, Mapping[str, Any]],
    template_ids: Mapping[str, Sequence[str]],
) -> list[tuple[str, str]]:
    """(error key, message) per Template the dataset needs and the instance lacks.

    Each missing title is named once. A title several Templates carry is left
    to the ambiguity check, which runs before this one.
    """
    errors: list[tuple[str, str]] = []
    seen: set[str] = set()
    for level, entity in required_lookups(profile, roles, roots, values_by_node):
        titles = lookup_titles(profile, level, entity)
        if titles[0] in seen:
            continue
        seen.add(titles[0])
        try:
            found = find_template_id(template_ids, titles)
        except AmbiguousTemplateError:
            continue
        if found is None:
            errors.append((f"template:{level}", missing_template_message(titles[0])))
    return errors


def declared_for_empty_assay(profile: ProfileSpec, node: Any) -> list[str]:
    """The data-file entity an empty Assay record's entity declares, if any."""
    name = declared_data_file_entity(profile, node.entity_type)
    return [name] if name else []
