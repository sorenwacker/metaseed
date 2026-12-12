"""Creating the SEEK resources below a Study: Samples, data files and SOPs.

Split from :mod:`metaseed.seek.placement`, which creates the Investigation,
Study and Assay levels and dispatches each node to the function for its level.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.seek.context import SyncContext
from metaseed.seek.isa_types import (
    PROTOCOL_ATTRIBUTE,
    entity_level,
    input_field_of,
    is_template_bound,
    protocol_attribute_of,
    title_attribute_of,
)
from metaseed.seek.metadata import (
    REGISTERED_DATA_FILE,
    registered_data_file,
)
from metaseed.seek.sample_values import value_differences
from metaseed.seek.streams import (
    skipped_under_stream,
)
from metaseed.seek.templates import (
    CHAIN_LEVELS,
    LEVEL_ORDER,
)
from metaseed.seek.values import sample_data
from metaseed.specs.taxon import export_values

if TYPE_CHECKING:
    from collections.abc import Mapping


# An untagged Sample-role node's depth under its Study decides its place in the
# material chain, mirroring CHAIN_LEVELS: 0 = source, 1 = sample collection,
# 2+ = assay material. Named from the one list so the two cannot drift apart.
_ASSAY_DEPTH = CHAIN_LEVELS.index("assay")


def sample_level(ctx: SyncContext, entity_name: str, depth: int) -> str:
    """The chain level of a Sample-role node: from its tags, else its depth."""
    level = entity_level(ctx.profile.entities.get(entity_name))
    if level is not None:
        return level
    if depth >= _ASSAY_DEPTH:
        return "assay"
    return LEVEL_ORDER[depth]


def _input_key(ctx: SyncContext, sample_type_id: str) -> str:
    """The attribute SEEK names a type's input link by: its predecessor's title."""
    predecessor = ctx.linked_type_of.get(sample_type_id)
    title_attribute = ctx.title_attribute_by_type.get(predecessor or "", "Title")
    return f"Input ({title_attribute})"


def _assay_target(
    ctx: SyncContext, entity_name: str, referenced_assay: str | None
) -> tuple[str | None, str | None]:
    """(SEEK assay id, its Sample Type id) a material belongs to."""
    if referenced_assay is None:
        return None, None
    per_entity = ctx.assay_entity_types.get(referenced_assay)
    if per_entity and entity_name in per_entity:
        return per_entity[entity_name]
    return referenced_assay, ctx.assay_sample_type.get(referenced_assay)


def _sample_target(
    ctx: SyncContext,
    entity_name: str,
    level: str,
    referenced_assay: str | None,
    study_id: str | None,
) -> tuple[str | None, list[str] | None]:
    """(Sample Type id, linked SEEK assay ids) a sample at ``level`` goes in."""
    if level in ("material", "assay") or referenced_assay is not None:
        linked_assay, sample_type_id = _assay_target(ctx, entity_name, referenced_assay)
        return sample_type_id, [linked_assay] if linked_assay else None
    if study_id is None:
        return None, None
    if level == "sample_collection":
        return ctx.study_collection_type.get(study_id), None
    return ctx.study_source_type.get(study_id), None


def place_sample(
    ctx: SyncContext,
    node: Any,
    values: Mapping[str, Any],
    title: str,
    study_id: str | None = None,
    assay_id: str | None = None,
    parent_sample_id: str | None = None,
    depth: int = 0,
) -> str | None:
    """Create one Sample at its place in the ISA material chain.

    The chain SEEK's ISA-JSON exporter walks is Source -> Sample -> assay
    material, each naming its predecessor. Which Sample Type a node belongs to
    follows from its level -- its title tag when the entity is template-bound,
    else how deep it sits in the nesting:

    - depth 0 (directly under a Study) -> the Study's Source type
    - depth 1 (under a Source) -> the Study's Sample Collection type
    - depth 2+ (under a Sample) -> the Sample Type owned by the Assay it names

    A node *nested under an Assay* (``assay_id``) sits outside the chain —
    profiles without the material levels hang Samples off Assays directly, the
    shape SEEK itself models. Such a Sample goes in that Assay's own type,
    linked to it; a declared assay reference still wins, because explicit data
    beats tree position.

    Returns the created SEEK sample id, so the next level down can name it.
    """
    r = ctx.result
    entity = ctx.profile.entities.get(node.entity_type)
    level = sample_level(ctx, node.entity_type, depth)
    referenced_assay = referenced_assay_id(ctx, node.entity_type, values) or assay_id
    sample_type_id, assay_ids = _sample_target(
        ctx, node.entity_type, level, referenced_assay, study_id
    )
    if skipped_under_stream(ctx, node, referenced_assay):
        return None
    if sample_type_id in ctx.mislinked_types:
        r.skipped.append(
            (
                node.id,
                f"{node.entity_type} was not pushed: its Assay's Sample Type on SEEK "
                "takes its input from another type (see the errors)",
            )
        )
        return None
    if sample_type_id is None:
        r.unlinked.append(
            (
                node.id,
                f"{node.entity_type} has no Sample Type to go in — an assay "
                "material must name an Assay that exists, and a Source or Sample "
                "must sit under a Study",
            )
        )
        return None
    if assay_ids:
        # The post-walk reachability check reads this: a chain is reachable
        # from the Investigation once any node in it holds an Assay link.
        ctx.assay_linked_nodes.add(node.id)

    bound = is_template_bound(entity)
    data = sample_data(
        export_values(entity.fields, values) if entity is not None else values,
        ctx.text_list_fields_by_entity.get(node.entity_type, frozenset()),
        route_core=not bound,
    )
    if bound and entity is not None:
        for field in entity.fields:
            if field.seek_attribute_type == REGISTERED_DATA_FILE and field.name in data:
                file_id = registered_data_file(
                    ctx, node.id, data[field.name], field.name
                )
                if file_id is None:
                    del data[field.name]
                else:
                    data[field.name] = file_id
    title_attribute = title_attribute_of(entity) if bound else "Title"
    # SEEK derives a Sample's title from its title attribute and rejects a
    # blank one; fall back to the same non-blank title the ISA levels use.
    data.setdefault(title_attribute, title)
    sample_title = str(data[title_attribute])

    input_field = input_field_of(entity) if bound else None
    if input_field is not None:
        # The profile references its predecessor by title instead of nesting;
        # resolve it among what is already placed in the predecessor type.
        named = data.pop(input_field, None)
        predecessor_type = ctx.linked_type_of.get(sample_type_id)
        names = named if isinstance(named, list) else [named] if named else []
        resolved = [
            ctx.sample_by_type_and_title.get((predecessor_type or "", str(n)))
            for n in names
        ]
        missing = [str(n) for n, s in zip(names, resolved, strict=True) if not s]
        if missing:
            # Not pushed: the chain is broken here whatever else is sent, and
            # the installed templates require the input, so SEEK would refuse
            # it anyway -- with a message naming the attribute, not the cause.
            r.unlinked.append(
                (
                    node.id,
                    f"{node.entity_type} names {', '.join(missing)!r} as its input, but "
                    "no sample with that title was placed in the preceding level",
                )
            )
            return None
        predecessor_ids = [s for s in resolved if s]
    else:
        predecessor_ids = [parent_sample_id] if parent_sample_id is not None else []
    if predecessor_ids:
        # The exporter reads this as the sample's input and fails without it.
        # Every input is linked: a material may come from several samples.
        data.setdefault(_input_key(ctx, sample_type_id), predecessor_ids)
        for predecessor in predecessor_ids:
            ctx.successor_nodes.setdefault(predecessor, []).append(node.id)
    if level != "source" or referenced_assay is not None:
        # The exporter rejects a Sample with no protocol. The attribute stays
        # optional on the Sample Type -- a Sample created by other means must not
        # be refused -- but every Sample this sync creates names its step.
        protocol = (
            ctx.assay_protocol.get(referenced_assay, title)
            if referenced_assay
            else title
        )
        protocol_attribute = (
            protocol_attribute_of(entity) if bound else PROTOCOL_ATTRIBUTE
        )
        data.setdefault(protocol_attribute, protocol)

    key = (sample_type_id, sample_title)
    handled, placed = _reuse_placed_sample(ctx, node, key, data)
    if handled:
        return placed

    sample_id = r.samples[node.id] = ctx.client.create_sample(
        sample_type_id=sample_type_id,
        project_id=ctx.project_id,
        data=data,
        assay_ids=assay_ids,
        study_id=study_id,
    )
    ctx.sample_by_type_and_title[key] = sample_id
    ctx.sample_values_by_type_and_title[key] = dict(data)
    return sample_id


def _reuse_placed_sample(
    ctx: SyncContext, node: Any, key: tuple[str, str], data: Mapping[str, Any]
) -> tuple[bool, str | None]:
    """Reuse the sample this push or a previous one placed under ``key``.

    Reused, for the same reason the containers are, because pushing twice made
    a second copy of every sample; but only when the values agree. A row of the
    same title with other values is a different record, and merging it dropped
    its values without a word (#536): it is reported and not sent.

    Returns:
        ``(True, id)`` for a reused sample, ``(True, None)`` for a refused row,
        ``(False, None)`` when no sample of that title exists yet.
    """
    r = ctx.result
    sample_type_id, sample_title = key
    placed = ctx.sample_by_type_and_title.get(key)
    if placed is not None:
        where = "placed earlier in this push"
        earlier = ctx.sample_values_by_type_and_title.get(key, {})
    else:
        placed = ctx.client.find_sample_id_by_title(
            sample_title, sample_type_id=sample_type_id
        )
        if placed is None:
            return False, None
        where = f"already on SEEK (sample {placed})"
        earlier = ctx.client.sample_values(placed)
    differences = value_differences(earlier, data)
    if differences:
        r.skipped.append(
            (
                node.id,
                f"{node.entity_type} {sample_title!r} has the title of a sample "
                f"{where} with other values ({'; '.join(differences)}). A push "
                "does not change a sample: give this row a title of its own, or "
                "change the sample in SEEK",
            )
        )
        return True, None
    r.reused[node.id] = placed
    r.samples[node.id] = placed
    ctx.sample_by_type_and_title[key] = placed
    ctx.sample_values_by_type_and_title.setdefault(key, dict(data))
    return True, placed


def referenced_assay_id(
    ctx: SyncContext, entity_type: str, values: Mapping[str, Any]
) -> str | None:
    """The SEEK Assay id a material names, if any.

    An Assay measures materials derived from many Samples, so a material names
    its Assay by reference rather than nesting under it — containment cannot
    express that shape.

    Only fields the profile declares as references to an Assay-role entity are
    read. Scanning every value would link a material whose *name* happens to
    equal some assay's identifier — silently, and to the wrong Assay.
    """
    for field_name in ctx.assay_reference_fields.get(entity_type, ()):
        value = values.get(field_name)
        if isinstance(value, str) and value in ctx.assay_id_by_identifier:
            return ctx.assay_id_by_identifier[value]
    return None


def collect_file(
    ctx: SyncContext, node: Any, values: Mapping[str, Any], study_id: str | None
) -> None:
    if study_id is None:
        ctx.result.skipped.append((node.id, "data file has no study parent"))
        return
    name_f, url_f = ctx.file_fields_by_entity.get(node.entity_type, (None, None))
    filename = str((name_f and values.get(name_f)) or node.id)
    location = str((url_f and values.get(url_f)) or "")
    ctx.files_by_study.setdefault(study_id, []).append((filename, location))


def place_sop(
    ctx: SyncContext,
    node: Any,
    values: Mapping[str, Any],
    title: str,
    assay_id: str | None,
) -> None:
    """Register an SOP by its document's location, linked to the Assay above it.

    An SOP already registered under the same title in the project is reused, so
    a second push does not make a copy. One without a location is reported as
    skipped: SEEK holds an SOP's document, and there is none to point at.
    """
    name_f, url_f = ctx.file_fields_by_entity.get(node.entity_type, (None, None))
    location = str((url_f and values.get(url_f)) or "")
    if not location:
        ctx.result.skipped.append(
            (node.id, f"SOP {title!r} has no location URL to register it by")
        )
        return
    existing = ctx.client.find_sop_id_by_title(title, project_id=ctx.project_id)
    if existing is not None:
        ctx.result.sops[node.id] = existing
        ctx.result.reused[node.id] = existing
        return
    filename = str((name_f and values.get(name_f)) or location.rsplit("/", 1)[-1])
    try:
        ctx.result.sops[node.id] = ctx.client.create_sop(
            title=title,
            project_id=ctx.project_id,
            url=location,
            original_filename=filename,
            description=values.get("description") or None,
            assay_ids=[assay_id] if assay_id else None,
        )
    except Exception as exc:
        # SEEK fetches a remote link when it registers it and answers only
        # "bad upload" when the link does not resolve.
        if "bad upload" not in str(exc):
            raise
        ctx.result.errors.append(
            (node.id, f"SEEK could not reach the SOP's location {location}: {exc}")
        )
