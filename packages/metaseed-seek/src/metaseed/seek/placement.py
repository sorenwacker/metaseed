"""Creating the SEEK resource for one node of the dataset tree.

One function per ISA level. Each takes the sync's context, creates what SEEK
needs at that level, and records the ids the levels below it will need.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from metaseed.seek.context import SyncContext
from metaseed.seek.isa_types import (
    PROTOCOL_ATTRIBUTE,
    entity_level,
    input_field_of,
    is_template_bound,
    protocol_attribute_of,
    sample_type_attributes,
    title_attribute_of,
)
from metaseed.seek.metadata import (
    REGISTERED_DATA_FILE,
    extended_metadata_for,
    registered_data_file,
)
from metaseed.seek.payloads import ASSAY_CLASS_IDS, sample_attribute
from metaseed.seek.provision import cv_ids_for_entity
from metaseed.seek.required_templates import (
    assay_kind,
    bound_assay_entities,
    declared_for_empty_assay,
    lookup_titles,
    missing_template_message,
)
from metaseed.seek.roles import jerm_class_in_profile
from metaseed.seek.sample_values import value_differences
from metaseed.seek.streams import (
    chain_stream,
    place_profile_stream,
    profile_stream_of,
    skipped_under_stream,
    study_stream,
)
from metaseed.seek.templates import (
    CHAIN_LEVELS,
    LEVEL_ORDER,
    AmbiguousTemplateError,
    find_template_id,
)
from metaseed.seek.values import sample_data, title_of
from metaseed.specs.taxon import export_values

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from metaseed.seek.ports import IsaWriter
    from metaseed.specs.schema import EntityDefSpec


def record_title(
    entity: EntityDefSpec | None, jerm_class: str | None, values: Mapping[str, Any]
) -> str | None:
    """The title the push gives this record in SEEK, or ``None`` if it has none.

    A Sample is titled by its Sample Type's title attribute -- the template's
    title-tagged column, or the core ``Title`` an identity field routes to --
    and falls back, like every other record, to :func:`title_of`.
    """
    if jerm_class == "Sample":
        bound = is_template_bound(entity)
        attribute = title_attribute_of(entity) if bound else "Title"
        value = sample_data(values, frozenset(), route_core=not bound).get(attribute)
        if value not in (None, "", [], {}) and str(value).strip():
            return str(value)
    return title_of(entity, values)


def place_node(
    ctx: SyncContext,
    node: Any,
    investigation_id: str | None,
    study_id: str | None,
    assay_id: str | None = None,
    parent_sample_id: str | None = None,
    depth: int = 0,
) -> tuple[str | None, str | None, str | None, str | None, int]:
    """Create the SEEK resource for one node; return the ids to thread to children.

    ``parent_sample_id`` and ``depth`` carry the ISA material chain down the
    walk: each Sample-role node names the one above it as its input, and its
    depth decides which Sample Type it belongs to.
    """
    r = ctx.result
    values = ctx.values_by_node.get(node.id, {})
    jerm_class = jerm_class_in_profile(ctx.profile, node.entity_type, ctx.roles)
    # Never None here: the sync refuses a dataset with an untitled record
    # before placing anything (``untitled_records``).
    title = (
        record_title(ctx.profile.entities.get(node.entity_type), jerm_class, values)
        or node.id
    )
    description = values.get("description")
    next_investigation, next_study, next_assay = investigation_id, study_id, assay_id
    next_sample, next_depth = parent_sample_id, depth

    try:
        if jerm_class == "Investigation":
            # A second push of the same dataset used to create a second copy of
            # everything under it. What a previous push made is found by title
            # within the project and reused, the same rule the Sample Type
            # lookup already followed.
            #
            # By title, because SEEK's ids stay in SEEK: nothing here records
            # them. The cost is that renaming a record in the dataset makes the
            # next push create a new one and leave the old behind, which is a
            # rename to do in both places rather than state to keep in step.
            existing = ctx.client.find_investigation_id_by_title(
                title, project_id=ctx.project_id
            )
            if existing is not None:
                r.reused[node.id] = existing
                next_investigation = r.investigations[node.id] = existing
                return (
                    next_investigation,
                    next_study,
                    next_assay,
                    next_sample,
                    next_depth,
                )
            next_investigation = r.investigations[node.id] = (
                ctx.client.create_investigation(
                    title=title,
                    project_id=ctx.project_id,
                    description=description,
                    # Without this SEEK refuses to export the Investigation as
                    # ISA-JSON, whatever its Studies and Assays look like.
                    isa_json_compliant=True,
                    sharing=ctx.sharing,
                )
            )
        elif jerm_class == "Study":
            if investigation_id is None:
                r.skipped.append((node.id, "study has no investigation parent"))
            else:
                next_study = r.studies[node.id] = place_study(
                    ctx, title, investigation_id, node, values
                )
        elif jerm_class == "Assay":
            if study_id is None:
                r.skipped.append((node.id, "assay has no study parent"))
            else:
                next_assay = r.assays[node.id] = place_assay(
                    ctx, node, title, study_id, values, parent_assay_id=assay_id
                )
        elif jerm_class == "Sample":
            next_sample = place_sample(
                ctx, node, values, title, study_id, assay_id, parent_sample_id, depth
            )
            next_depth = depth + 1
        elif jerm_class == "DataFile":
            collect_file(ctx, node, values, study_id)
        elif jerm_class == "SOP":
            place_sop(ctx, node, values, title, assay_id)
        else:
            r.skipped.append(
                (
                    node.id,
                    f"{node.entity_type} has no SEEK role, so it maps to no ISA "
                    "level — set one in the Spec Builder (Sample, Assay, Study or "
                    "Investigation) to include it",
                )
            )
    except Exception as exc:  # one bad node must not abort the batch
        r.errors.append((node.id, str(exc)))
    ctx.placed_nodes += 1
    if ctx.on_progress is not None:
        ctx.on_progress(ctx.placed_nodes, ctx.total_nodes)
    return next_investigation, next_study, next_assay, next_sample, next_depth


def placeholder_sample_type_id(
    client: IsaWriter, profile_name: str, project_id: str
) -> str:
    """A Sample Type that exists only to get a new Study past validation.

    ``ISAStudy`` validates the Sample Collection type's input attribute *before*
    ``save`` assigns it the real Source type, and the check requires a link to a
    Sample Type that already exists. For a new Study the Source type does not
    exist yet, so any existing id serves; ``save`` then overwrites it. Reused by
    title so a re-sync does not accumulate copies.
    """
    title = f"{profile_name} ISA placeholder"
    existing = client.find_sample_type_id_by_title(title, project_id=project_id)
    if existing is not None:
        return existing
    return client.create_sample_type(
        title=title,
        project_id=project_id,
        attributes=[
            sample_attribute(
                title="Title",
                attribute_type_id=client.sample_attribute_type_id("String"),
                required=True,
                is_title=True,
                pos=1,
            )
        ],
    )


def chain_entity(ctx: SyncContext, level: int) -> EntityDefSpec | None:
    """The profile entity describing the material chain at ``level`` (0 = Source)."""
    if level >= len(ctx.chain_entities):
        return None
    return ctx.profile.entities.get(ctx.chain_entities[level])


def chain_entity_name(ctx: SyncContext, level: int) -> str:
    """The chain entity's NAME at ``level``, or "" past the chain's end."""
    if level >= len(ctx.chain_entities):
        return ""
    return ctx.chain_entities[level]


def template_id_for(
    ctx: SyncContext, level: str, entity: EntityDefSpec | None
) -> str | None:
    """The Template id for one level of the chain, or ``None`` with an error.

    Reported rather than skipped: without a Template the push still succeeds and
    the export then fails inside SEEK, naming nothing useful.
    """
    titles = lookup_titles(ctx.profile, level, entity)
    title = titles[0]
    try:
        template_id = find_template_id(ctx.template_ids, titles)
    except AmbiguousTemplateError as exc:
        ctx.result.errors.append((f"template:{level}", str(exc)))
        return None
    if template_id is None:
        ctx.result.errors.append((f"template:{level}", missing_template_message(title)))
    return template_id


def _types_with_titles(
    fetch: Callable[[], dict[str, str]],
    *titles: str,
    delays: tuple[float, ...] = (0.2, 0.5, 1.0, 2.0),
) -> dict[str, str]:
    """Fetch a title -> Sample Type id map, waiting out a stale read.

    SEEK's list routes can momentarily omit a record that was just created (its
    authorization tables are maintained by background jobs, and heavy deletions
    queue behind them). One stale read right after ``create_isa_study`` would
    turn every Source under the Study into an unlinked sample, so the lookup
    retries briefly until the expected titles appear. The normal case sees them
    on the first read and never sleeps.
    """
    types = fetch()
    for delay in delays:
        if all(t in types for t in titles):
            break
        time.sleep(delay)
        types = fetch()
    return types


def _register_type(
    ctx: SyncContext,
    type_id: str,
    entity: EntityDefSpec | None,
    linked_to: str | None,
) -> None:
    """Remember what the levels below need to know about a created type."""
    ctx.title_attribute_by_type[type_id] = title_attribute_of(entity)
    if linked_to is not None:
        ctx.linked_type_of[type_id] = linked_to


def _template_attributes(ctx: SyncContext, template_id: str | None) -> dict[str, str]:
    """Attribute title -> id on the template, fetched once per template."""
    if template_id is None:
        return {}
    cache = ctx.template_attribute_cache
    if template_id not in cache:
        cache[template_id] = ctx.client.template_attribute_ids(template_id)
    return cache[template_id]


def place_study(
    ctx: SyncContext,
    title: str,
    investigation_id: str,
    node: Any,
    values: Mapping[str, Any],
) -> str:
    """Reuse or create a compliant Study; its stream follows its first Assay.

    A Study is ISA-JSON compliant only once it owns a Source and a Sample
    Collection Sample Type, in that order, the second linking back to the first.
    They are structural: the Assays' types chain to the Sample Collection type
    whether or not any Sample is stored in it.
    """
    source_entity = chain_entity(ctx, 0)
    collection_entity = chain_entity(ctx, 1)
    existing = ctx.client.find_study_id_by_title(
        title, investigation_id=investigation_id
    )
    if existing is not None:
        # Recorded like every other reuse, so synced_count minus the ledger
        # says what this push actually created.
        ctx.result.reused[f"study:{title}"] = existing
        # Its Sample Types and stream already exist too; remember them so the
        # Assays and Samples below attach to what is there.
        types = ctx.client.study_sample_type_ids(existing)
        source_id = types.get(f"{title} - Source")
        if source_id is not None:
            ctx.study_source_type[existing] = source_id
            _register_type(ctx, source_id, source_entity, None)
        collection_id = types.get(f"{title} - Sample Collection")
        if collection_id is not None:
            ctx.study_collection_type[existing] = collection_id
            _register_type(ctx, collection_id, collection_entity, source_id)
        ctx.study_titles[existing] = title
        return existing

    source_title = f"{title} - Source"
    collection_title = f"{title} - Sample Collection"
    source_template = template_id_for(ctx, "source", source_entity)
    collection_template = template_id_for(ctx, "sample_collection", collection_entity)
    study_id = ctx.client.create_isa_study(
        title=title,
        investigation_id=investigation_id,
        source_title=source_title,
        source_attributes=sample_type_attributes(
            source_entity,
            level="source",
            isa_tag_ids=ctx.isa_tag_ids,
            cv_ids=cv_ids_for_entity(ctx.cv_ids, chain_entity_name(ctx, 0)),
            template_attribute_ids=_template_attributes(ctx, source_template),
        ),
        sharing=ctx.sharing,
        extended_metadata=extended_metadata_for(ctx, node, values),
        description=_record_text(values.get("description")),
        experimentalists=_record_text(values.get("experimentalists")),
        source_template_id=source_template,
        collection_template_id=collection_template,
        collection_title=collection_title,
        collection_attributes=sample_type_attributes(
            collection_entity,
            level="sample_collection",
            isa_tag_ids=ctx.isa_tag_ids,
            cv_ids=cv_ids_for_entity(ctx.cv_ids, chain_entity_name(ctx, 1)),
            linked_sample_type_id=ctx.placeholder_type_id,
            template_attribute_ids=_template_attributes(ctx, collection_template),
        ),
    )
    types = _types_with_titles(
        lambda: ctx.client.study_sample_type_ids(study_id),
        source_title,
        collection_title,
    )
    source_id = types.get(source_title)
    if source_id is not None:
        ctx.study_source_type[study_id] = source_id
        ctx.result.sample_types.append(source_id)
        _register_type(ctx, source_id, source_entity, None)
    collection_id = types.get(collection_title)
    if collection_id is not None:
        ctx.study_collection_type[study_id] = collection_id
        ctx.result.sample_types.append(collection_id)
        _register_type(ctx, collection_id, collection_entity, source_id)
    ctx.study_titles[study_id] = title
    return study_id


def _input_reference(entity: EntityDefSpec) -> str | None:
    """The entity an ``Input`` field declares it references, if any."""
    for field in entity.fields:
        if field.isa_tag == "input" and field.reference:
            return field.reference.split(".")[0]
    return None


def _assay_chains(ctx: SyncContext, entity_names: list[str]) -> list[list[str]]:
    """Group assay-level entities into the linear chains SEEK can hold.

    An entity whose Input references another assay-level entity continues that
    entity's chain; one referencing a study-level entity (or nothing, at the
    material level) starts a new one; an unreferenced data-file entity joins
    the chain still ending in a material, else the last chain.
    """
    chains: list[list[str]] = []
    chain_of: dict[str, int] = {}
    for name in entity_names:
        reference = _input_reference(ctx.profile.entities[name])
        if reference in chain_of:
            index = chain_of[reference]
        elif (
            reference is None
            and chains
            and (entity_level(ctx.profile.entities[name]) == "assay")
        ):
            # Continue a chain still ending in a material, else the last one.
            open_chains = [
                i
                for i, c in enumerate(chains)
                if entity_level(ctx.profile.entities[c[-1]]) == "material"
            ]
            index = open_chains[0] if open_chains else len(chains) - 1
        else:
            chains.append([])
            index = len(chains) - 1
        chains[index].append(name)
        chain_of[name] = index
    return chains


def _create_assay(
    ctx: SyncContext,
    title: str,
    study_id: str,
    entity: EntityDefSpec | None,
    entity_name: str,
    level: str,
    input_type_id: str | None,
    extended_metadata: tuple[str, dict[str, Any]] | None = None,
    stream_id: str | None = None,
    assay_kind: tuple[int, str | None] = (ASSAY_CLASS_IDS["EXP"], None),
    record: Mapping[str, Any] | None = None,
) -> tuple[str, str | None]:
    """Create one SEEK Assay in a stream (the Study's by default) with its type.

    ``assay_kind`` is SEEK's assay class id and assay type URI; an Assay record
    that names neither is experimental, of SEEK's default type. ``record`` holds
    the profile Assay's values, whose ``description`` and ``tags`` go on the
    SEEK Assay itself (#525).
    """
    record = record or {}
    sample_type_title = f"{title} - Sample Type"
    template = template_id_for(ctx, level, entity)
    assay_id = ctx.client.create_isa_assay(
        title=title,
        study_id=study_id,
        assay_class_id=assay_kind[0],
        assay_type_uri=assay_kind[1],
        assay_stream_id=stream_id or study_stream(ctx, study_id),
        input_sample_type_id=input_type_id,
        sample_type_title=sample_type_title,
        sharing=ctx.sharing,
        extended_metadata=extended_metadata,
        description=_record_text(record.get("description")),
        sample_type_template_id=template,
        sample_type_attributes=sample_type_attributes(
            entity,
            level=level,
            isa_tag_ids=ctx.isa_tag_ids,
            cv_ids=cv_ids_for_entity(ctx.cv_ids, entity_name),
            linked_sample_type_id=input_type_id,
            template_attribute_ids=_template_attributes(ctx, template),
        ),
    )
    owned = _types_with_titles(
        lambda: ctx.client.assay_sample_type_ids(assay_id), sample_type_title
    ).get(sample_type_title)
    if owned is not None:
        ctx.assay_sample_type[assay_id] = owned
        _register_type(ctx, owned, entity, input_type_id)
    ctx.assay_protocol[assay_id] = title
    tags = record.get("tags")
    if tags:
        # SEEK's ISA Assay form takes no tags; the JSON:API sets them.
        ctx.client.set_assay_tags(
            assay_id, [str(t) for t in (tags if isinstance(tags, list) else [tags])]
        )
    return assay_id, owned


def _record_text(value: Any) -> str | None:
    """A record field's value as SEEK's text attribute takes it, or None if empty."""
    if value is None or value in ("", []):
        return None
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value)


def _reuse_assay(
    ctx: SyncContext,
    node: Any,
    title: str,
    study_id: str,
    existing: str,
    values: Mapping[str, Any],
) -> None:
    """Record a previously created Assay the way creating it would have.

    Everything a material needs to find its Assay and its Sample Type on a
    re-push -- the identifier map, the protocol, the owned type and, for a
    profile Assay that became several SEEK Assays, each entity's -- used to be
    recorded only on creation, so a second push placed no materials (#260).
    """
    ctx.result.reused[f"assay:{title}"] = existing
    ctx.assay_protocol[existing] = title
    for key in ("identifier", "unique_id", "name", "title"):
        marker = values.get(key)
        if marker:
            ctx.assay_id_by_identifier.setdefault(str(marker), existing)
    collection_id = ctx.study_collection_type.get(study_id)
    entity_names = assay_entities(ctx, node)
    if not entity_names:
        owned = ctx.client.assay_sample_type_ids(existing).get(f"{title} - Sample Type")
        if owned is not None:
            ctx.assay_sample_type[existing] = owned
            _register_type(ctx, owned, chain_entity(ctx, 2), collection_id)
            _check_reused_link(ctx, title, owned, collection_id)
        return
    type_by_entity: dict[str, str] = {}
    if source_id := ctx.study_source_type.get(study_id):
        type_by_entity[chain_entity_name(ctx, 0)] = source_id
    if collection_id is not None:
        type_by_entity[chain_entity_name(ctx, 1)] = collection_id
    for chain in _assay_chains(ctx, entity_names):
        last_type_at: dict[str, str | None] = {"sample_collection": collection_id}
        for name in chain:
            entity = ctx.profile.entities[name]
            level = entity_level(entity) or "assay"
            template = entity.seek.template if entity.seek else None
            assay_title = (
                title if len(entity_names) == 1 else f"{title} ({template or name})"
            )
            before = "material" if level == "assay" else "sample_collection"
            input_type_id = type_by_entity.get(
                _input_reference(entity) or "",
                last_type_at.get(before) or collection_id,
            )
            assay_id = ctx.client.find_assay_id_by_title(assay_title, study_id=study_id)
            if assay_id is None:
                # A member the first push never got to (it failed partway):
                # created now, in the stream the reused members hang off.
                assay_id, owned = _create_assay(
                    ctx,
                    assay_title,
                    study_id,
                    entity,
                    name,
                    level,
                    input_type_id,
                    None,
                    stream_id=study_stream(ctx, study_id),
                    record=values,
                )
            else:
                owned = ctx.client.assay_sample_type_ids(assay_id).get(
                    f"{assay_title} - Sample Type"
                )
                if owned is not None:
                    ctx.assay_sample_type[assay_id] = owned
                    ctx.assay_protocol[assay_id] = assay_title
                    _register_type(ctx, owned, entity, input_type_id)
                    _check_reused_link(ctx, assay_title, owned, input_type_id)
            if owned is None:
                continue
            ctx.assay_entity_types.setdefault(existing, {})[name] = (assay_id, owned)
            type_by_entity[name] = owned
            last_type_at[level] = owned


def _check_reused_link(
    ctx: SyncContext, assay_title: str, owned: str, expected: str | None
) -> None:
    """Report a reused Sample Type whose input link on SEEK is another type.

    An earlier push could splice an Assay into the chain (#545); the reused
    type then takes its input from that Assay's type, and SEEK would refuse the
    Input of every material resolved along the chain (#550).
    """
    if expected is None:
        return
    held = ctx.client.sample_type_input_type_id(owned)
    if held is None or held == str(expected):
        return
    ctx.mislinked_types.add(owned)
    ctx.result.errors.append(
        (
            f"assay:{assay_title}",
            f"Assay {assay_title!r} on SEEK takes its input from Sample Type {held}, "
            f"not {expected} as the profile's chain does, so its materials were "
            "not pushed. Another Assay was likely spliced into its stream by an "
            "earlier push; delete this Study's Assays on SEEK and push again.",
        )
    )


def assay_entities(ctx: SyncContext, node: Any) -> list[str]:
    """The template-bound entities an Assay record becomes SEEK Assays of.

    Those under the record; with none under it, the data-file template its
    Assay entity declares, so it takes an empty Sample Type of that template
    rather than the generated assay template, which only an Assay entity
    declaring no data-file template needs (#544). Creation and reuse both ask here, so a re-push finds what the
    first push made.
    """
    return bound_assay_entities(ctx.profile, node) or declared_for_empty_assay(
        ctx.profile, node
    )


def place_assay(
    ctx: SyncContext,
    node: Any,
    title: str,
    study_id: str,
    values: Mapping[str, Any],
    parent_assay_id: str | None = None,
) -> str:
    """Reuse or create an Assay inside its stream, with its Sample Type.

    The stream is the record's parent when that is a profile-declared stream,
    else the Study's. A record whose ``assay_class`` is STREAM is itself made
    a stream (``place_profile_stream``).

    Returns the first SEEK Assay's id; a profile Assay that became several
    (one per assay-level entity under it) records the rest in
    ``ctx.assay_entity_types`` under that id.
    """
    kind = assay_kind(values)
    if kind[0] == ASSAY_CLASS_IDS["STREAM"]:
        return place_profile_stream(ctx, node, title, study_id, values)
    parent_stream = profile_stream_of(ctx, parent_assay_id)
    existing = ctx.client.find_assay_id_by_title(title, study_id=study_id)
    if existing is None:
        for name in bound_assay_entities(ctx.profile, node)[:1]:
            template = ctx.profile.entities[name].seek.template  # type: ignore[union-attr]
            existing = ctx.client.find_assay_id_by_title(
                f"{title} ({template or name})", study_id=study_id
            )
    if existing is not None:
        _reuse_assay(ctx, node, title, study_id, existing, values)
        return existing

    collection_id = ctx.study_collection_type.get(study_id)
    entity_names = assay_entities(ctx, node)
    # The profile Assay's own fields; every SEEK Assay it becomes carries them.
    metadata = extended_metadata_for(ctx, node, values)
    if not entity_names:
        # A chain of one: SEEK splices it into any line in the same stream
        # whose first assay also takes the sample collection as input.
        stream_id = chain_stream(
            ctx, title, study_id, 0, [chain_entity_name(ctx, 2)], parent_stream
        )
        assay_id, _ = _create_assay(
            ctx,
            title,
            study_id,
            chain_entity(ctx, 2),
            chain_entity_name(ctx, 2),
            "assay",
            collection_id,
            metadata,
            stream_id=stream_id,
            assay_kind=kind,
            record=values,
        )
    else:
        # SEEK Sample Type id per entity placed so far, so an entity whose
        # Input references another can link to that one's type.
        type_by_entity: dict[str, str] = {}
        if source_id := ctx.study_source_type.get(study_id):
            type_by_entity[chain_entity_name(ctx, 0)] = source_id
        if collection_id is not None:
            type_by_entity[chain_entity_name(ctx, 1)] = collection_id
        first_id: str | None = None
        for k, chain in enumerate(_assay_chains(ctx, entity_names)):
            stream_id = chain_stream(ctx, title, study_id, k, chain, parent_stream)
            last_type_at: dict[str, str | None] = {"sample_collection": collection_id}
            for name in chain:
                entity = ctx.profile.entities[name]
                level = entity_level(entity) or "assay"
                before = "material" if level == "assay" else "sample_collection"
                fallback = last_type_at.get(before) or collection_id
                input_type_id = type_by_entity.get(
                    _input_reference(entity) or "", fallback
                )
                template = entity.seek.template if entity.seek else None
                assay_title = (
                    title if len(entity_names) == 1 else f"{title} ({template or name})"
                )
                created_id, owned = _create_assay(
                    ctx,
                    assay_title,
                    study_id,
                    entity,
                    name,
                    level,
                    input_type_id,
                    metadata,
                    stream_id=stream_id,
                    assay_kind=kind,
                    record=values,
                )
                if first_id is None:
                    first_id = created_id
                if owned is not None:
                    ctx.assay_entity_types.setdefault(first_id, {})[name] = (
                        created_id,
                        owned,
                    )
                    type_by_entity[name] = owned
                    last_type_at[level] = owned
        assert first_id is not None
        assay_id = first_id
    # An AssayMaterial names its Assay by identifier, not by nesting under it.
    for key in ("identifier", "unique_id", "name", "title"):
        marker = values.get(key)
        if marker:
            ctx.assay_id_by_identifier.setdefault(str(marker), assay_id)
    return assay_id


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
