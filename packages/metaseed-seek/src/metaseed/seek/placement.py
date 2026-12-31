"""Creating the SEEK resource for one node of the dataset tree.

One function per ISA level. Each takes the sync's context, creates what SEEK
needs at that level, and records the ids the levels below it will need.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Any

from metaseed.seek.context import SyncContext
from metaseed.seek.errors import SeekApiError, SeekWriteUnanswered
from metaseed.seek.isa_types import (
    entity_level,
    is_template_bound,
    sample_type_attributes,
    title_attribute_of,
)
from metaseed.seek.metadata import (
    extended_metadata_for,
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
from metaseed.seek.reused_values import note_values_not_sent
from metaseed.seek.roles import jerm_class_in_profile
from metaseed.seek.sample_placement import collect_file, place_sample, place_sop
from metaseed.seek.streams import (
    chain_stream,
    place_profile_stream,
    profile_stream_of,
    reused_chain_stream,
)
from metaseed.seek.templates import (
    AmbiguousTemplateError,
    find_template_id,
)
from metaseed.seek.values import sample_data, title_of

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
                # Not returned from here: the node is counted towards the
                # progress total like every other (#820).
                r.reused[node.id] = existing
                next_investigation = r.investigations[node.id] = existing
                note_values_not_sent(
                    ctx,
                    node,
                    values,
                    kind="Investigation",
                    title=title,
                    seek_id=existing,
                    record={"description": _record_text(description)},
                )
            else:
                next_investigation = r.investigations[node.id] = (
                    ctx.client.create_investigation(
                        title=title,
                        project_id=ctx.project_id,
                        description=description,
                        # Without this SEEK refuses to export the Investigation
                        # as ISA-JSON, whatever its Studies and Assays look like.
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
    except Exception as exc:  # noqa: BLE001 - raising mid-batch loses the record of what SEEK already holds; reported per node
        r.errors.append((node.id, push_failure(exc)))
    ctx.placed_nodes += 1
    if ctx.on_progress is not None:
        ctx.on_progress(ctx.placed_nodes, ctx.total_nodes)
    return next_investigation, next_study, next_assay, next_sample, next_depth


def push_failure(exc: Exception) -> str:
    """What to report for a node SEEK could not take.

    A refusal names itself ("SEEK rejected ..."); a write SEEK did not answer
    may be on SEEK, which a second push finds and reuses (#907); anything else
    is named by its kind, since ``str(KeyError('data'))`` is just ``'data'``
    (#645).
    """
    if isinstance(exc, SeekApiError):
        return str(exc)
    if isinstance(exc, SeekWriteUnanswered):
        return f"{exc}. Push again: a second push finds it by its title and reuses it."
    return f"{type(exc).__name__}: {exc}"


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
        # Recorded like every other reuse, so the result says what this push
        # found already on SEEK.
        ctx.result.reused[f"study:{title}"] = existing
        note_values_not_sent(
            ctx,
            node,
            values,
            kind="Study",
            title=title,
            seek_id=existing,
            record={
                "description": _record_text(values.get("description")),
                "experimentalists": _record_text(values.get("experimentalists")),
            },
        )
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


@dataclass
class AssayPlan:
    """How every SEEK Assay one profile Assay record becomes is created.

    Planned once by ``place_assay``, so a member a re-push creates in
    ``_reuse_assay`` gets the class, type, Extended Metadata and stream the
    first push gave its siblings (#799).

    Attributes:
        ctx: The sync's state.
        node: The profile Assay record's node.
        title: The record's title, which names its SEEK Assays.
        study_id: The SEEK Study the Assays belong to.
        values: The record's values.
        kind: SEEK's assay class id and assay type URI (``assay_kind``).
        parent_stream: The profile-declared stream the record is nested in,
            else None (the Study's stream or a stream of its own).
    """

    ctx: SyncContext
    node: Any
    title: str
    study_id: str
    values: Mapping[str, Any]
    kind: tuple[int, str | None]
    parent_stream: str | None

    @cached_property
    def metadata(self) -> tuple[str, dict[str, Any]] | None:
        """The record's Extended Metadata, read when its first Assay is created.

        Not before: it registers a Registered Data file value as a SEEK
        DataFile, which a re-push that creates nothing must not do.
        """
        return extended_metadata_for(self.ctx, self.node, self.values)


def _create_assay(
    plan: AssayPlan,
    title: str,
    entity: EntityDefSpec | None,
    entity_name: str,
    level: str,
    input_type_id: str | None,
    stream_id: str,
) -> tuple[str, str | None]:
    """Create one SEEK Assay of ``plan`` in ``stream_id`` with its Sample Type.

    ``title`` is this SEEK Assay's: the record's, or the record's with its
    entity's template when the record becomes several. The record's
    ``description`` and ``tags`` go on the SEEK Assay itself (#525).
    """
    ctx = plan.ctx
    sample_type_title = f"{title} - Sample Type"
    template = template_id_for(ctx, level, entity)
    assay_id = ctx.client.create_isa_assay(
        title=title,
        study_id=plan.study_id,
        assay_class_id=plan.kind[0],
        assay_type_uri=plan.kind[1],
        assay_stream_id=stream_id,
        input_sample_type_id=input_type_id,
        sample_type_title=sample_type_title,
        sharing=ctx.sharing,
        extended_metadata=plan.metadata,
        description=_record_text(plan.values.get("description")),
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
    tags = plan.values.get("tags")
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


def _reuse_assay(plan: AssayPlan, existing: str) -> None:
    """Record a previously created Assay the way creating it would have.

    Everything a material needs to find its Assay and its Sample Type on a
    re-push -- the identifier map, the protocol, the owned type and, for a
    profile Assay that became several SEEK Assays, each entity's -- used to be
    recorded only on creation, so a second push placed no materials (#260).
    A member the first push never got to (it failed partway) is created now
    from ``plan``, in the stream its chain was placed in (#799).
    """
    ctx, title, study_id = plan.ctx, plan.title, plan.study_id
    ctx.result.reused[f"assay:{title}"] = existing
    _note_assay_values_not_sent(plan, title, existing)
    ctx.assay_protocol[existing] = title
    for key in ("identifier", "unique_id", "name", "title"):
        marker = plan.values.get(key)
        if marker:
            ctx.assay_id_by_identifier.setdefault(str(marker), existing)
    collection_id = ctx.study_collection_type.get(study_id)
    entity_names = assay_entities(ctx, plan.node)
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
    for k, chain in enumerate(_assay_chains(ctx, entity_names)):
        stream_id: str | None = None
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
                stream_id = stream_id or reused_chain_stream(
                    ctx, title, study_id, k, chain, plan.parent_stream
                )
                assay_id, owned = _create_assay(
                    plan, assay_title, entity, name, level, input_type_id, stream_id
                )
            else:
                if assay_id != existing:
                    _note_assay_values_not_sent(plan, assay_title, assay_id)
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


def _note_assay_values_not_sent(plan: AssayPlan, title: str, seek_id: str) -> None:
    """Note what a reused SEEK Assay of ``plan`` holds otherwise.

    Each SEEK Assay a profile Assay became was created with the record's
    description, tags and Extended Metadata, so each is compared with them.
    """
    tags = plan.values.get("tags")
    note_values_not_sent(
        plan.ctx,
        plan.node,
        plan.values,
        kind="Assay",
        title=title,
        seek_id=seek_id,
        record={
            "description": _record_text(plan.values.get("description")),
            "tags": [str(t) for t in (tags if isinstance(tags, list) else [tags])]
            if tags
            else None,
        },
    )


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
    plan = AssayPlan(
        ctx,
        node,
        title,
        study_id,
        values,
        kind,
        profile_stream_of(ctx, parent_assay_id),
    )
    existing = ctx.client.find_assay_id_by_title(title, study_id=study_id)
    if existing is None:
        for name in bound_assay_entities(ctx.profile, node)[:1]:
            template = ctx.profile.entities[name].seek.template  # type: ignore[union-attr]
            existing = ctx.client.find_assay_id_by_title(
                f"{title} ({template or name})", study_id=study_id
            )
    if existing is not None:
        _reuse_assay(plan, existing)
        return existing

    collection_id = ctx.study_collection_type.get(study_id)
    entity_names = assay_entities(ctx, node)
    if not entity_names:
        # A chain of one: SEEK splices it into any line in the same stream
        # whose first assay also takes the sample collection as input.
        stream_id = chain_stream(
            ctx, title, study_id, 0, [chain_entity_name(ctx, 2)], plan.parent_stream
        )
        assay_id, _ = _create_assay(
            plan,
            title,
            chain_entity(ctx, 2),
            chain_entity_name(ctx, 2),
            "assay",
            collection_id,
            stream_id,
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
            stream_id = chain_stream(ctx, title, study_id, k, chain, plan.parent_stream)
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
                    plan, assay_title, entity, name, level, input_type_id, stream_id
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
        if first_id is None:
            raise ValueError(f"{title!r} has no assay chain to place under its study")
        assay_id = first_id
    # An AssayMaterial names its Assay by identifier, not by nesting under it.
    for key in ("identifier", "unique_id", "name", "title"):
        marker = values.get(key)
        if marker:
            ctx.assay_id_by_identifier.setdefault(str(marker), assay_id)
    return assay_id
