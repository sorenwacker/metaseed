"""Extended Metadata and registered-file values for the records a sync creates.

A Study or Assay entity that names an installed Extended Metadata Type
(``seek.extended_metadata``) has its scalar field values pushed into that type
on creation; a prefix group (``seek.extended_metadata_groups``) fills a nested
type. A ``Registered Data file`` attribute -- here or on a Sample Type column --
holds a reference to a SEEK DataFile, so the field's URL is registered as a
remote data file and the record receives its id. See
``docs/architecture/seek-isa-compliance.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING, Any

import httpx

from metaseed.seek.client import SeekApiError
from metaseed.seek.roles import SEEK_RECORD_ATTRIBUTES
from metaseed.seek.values import is_seek_attribute

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from metaseed.seek.context import SyncContext

REGISTERED_DATA_FILE = "Registered Data file"
_URL_SCHEMES = ("http://", "https://")


def registered_data_file(
    ctx: SyncContext, node_id: str, value: Any, title: str
) -> str | None:
    """The SEEK DataFile id a ``Registered Data file`` column holds for ``value``.

    SEEK stores such a column as a reference to a DataFile record, so a URL is
    registered as a remote data file (once per URL) and its id is what the
    column receives. A value that is not a URL cannot be registered; it is
    reported, not sent. Returns None when nothing can be sent.
    """
    if not isinstance(value, str) or not value.startswith(_URL_SCHEMES):
        ctx.result.notes.append(
            (
                node_id,
                f"{title!r} is a Registered Data file column and {value!r} is "
                "not a URL SEEK can register — not sent",
            )
        )
        return None
    if value not in ctx.data_file_by_url:
        basename = value.rstrip("/").rsplit("/", 1)[-1] or value
        # A previous push registered it already: reuse, as every other record.
        existing = ctx.client.find_data_file_id_by_title(
            basename, project_id=ctx.project_id
        )
        if existing is not None:
            ctx.data_file_by_url[value] = existing
            ctx.result.reused[f"{node_id}:{title}"] = existing
            return existing
        try:
            ctx.data_file_by_url[value] = ctx.client.create_data_file(
                title=basename,
                project_id=ctx.project_id,
                url=value,
                original_filename=basename,
            )
        except (SeekApiError, httpx.HTTPError) as exc:
            # SEEK checks the URL when registering a remote file; one it cannot
            # reach is a value not sent, not a record not created.
            ctx.result.notes.append(
                (node_id, f"{title!r}: SEEK could not register {value!r} — {exc}")
            )
            return None
        ctx.result.data_files[f"{node_id}:{title}"] = ctx.data_file_by_url[value]
    return ctx.data_file_by_url[value]


def _metadata_target(
    attributes_of: Callable[[str], dict[str, tuple[str | None, str]]],
    type_id: str,
    groups: Mapping[str, str],
    name: str,
) -> tuple[str | None, str, tuple[str | None, str]] | None:
    """Where a field lands in an Extended Metadata Type, or None if nowhere.

    Returns ``(nested attribute or None, attribute name, attribute info)``: a
    prefixed field (``site_latitude`` with ``{"site": "location"}``) lands in
    the nested type the prefix names, anything else on the type itself.
    """
    attributes = attributes_of(type_id)
    prefix = next((p for p in groups if name.startswith(p + "_")), None)
    if prefix is not None:
        nested_attribute = groups[prefix]
        nested_type = attributes.get(nested_attribute, (None, ""))[0]
        inner = name[len(prefix) + 1 :]
        nested = attributes_of(nested_type) if nested_type is not None else {}
        if inner in nested:
            return nested_attribute, inner, nested[inner]
        # No nested type to place it in -- SEEK's FAIR Data Station TTL import
        # builds only flat Extended Metadata Types, so a type set up that way
        # carries the grouped fields under their full names (``site_latitude``)
        # rather than in a nested ``location``. Fall back to the flat attribute
        # so those setups still receive the value.
        if name in attributes:
            return None, name, attributes[name]
        return None
    if name in attributes:
        return None, name, attributes[name]
    return None


@dataclass
class MetadataPlan:
    """Where a record's values land in its Extended Metadata Type, written nowhere.

    Attributes:
        type_title: The type the entity names (``seek.extended_metadata``).
        type_id: Its id on this SEEK, or None when no administrator installed it.
        values: The plain values by attribute; a nested type's under the
            attribute that links it.
        files: ``(nested attribute or None, attribute, field, value)`` of each
            value for a ``Registered Data file`` attribute, which SEEK holds as
            the id of a DataFile record, so it is known only once registered.
        unknown: The fields the type has no attribute for.
        references: The fields whose attribute holds a reference to another
            SEEK record, which no plain value can fill.
    """

    type_title: str
    type_id: str | None
    values: dict[str, Any] = dc_field(default_factory=dict)
    files: list[tuple[str | None, str, str, Any]] = dc_field(default_factory=list)
    unknown: list[str] = dc_field(default_factory=list)
    references: list[str] = dc_field(default_factory=list)


def plan_extended_metadata(
    ctx: SyncContext, node: Any, values: Mapping[str, Any]
) -> MetadataPlan | None:
    """Where an Investigation/Study/Assay node's values go as metadata; None if nowhere.

    The entity names the installed Extended Metadata Type; its scalar fields
    fill that type's attributes by name, and a prefix group (``site`` ->
    ``location``) fills a nested type from the ``site_*`` fields. Only reads
    SEEK, so a re-push can compare what it would send with what SEEK holds.
    """
    entity = ctx.profile.entities.get(node.entity_type)
    if entity is None or entity.seek is None:
        return None
    config = entity.seek
    type_title = config.extended_metadata
    if not type_title:
        return None
    # An Extended Metadata Type may reach SEEK two ways with two titles: created
    # from a JSON file under the profile's own name, or created by uploading the
    # model TTL, which SEEK titles "FDS <Level> - <profile> <version>". Accept
    # either, so the documented TTL admin flow works without renaming.
    from metaseed.seek.roles import entity_jerm_class, fair_ds_extended_metadata_title

    level = entity_jerm_class(node.entity_type, config.role, entity.ontology_term)
    candidate_titles = [type_title]
    if level:
        candidate_titles.append(
            fair_ds_extended_metadata_title(
                level, ctx.profile.name, ctx.profile.version
            )
        )
    type_id = next(
        (
            ctx.extended_metadata_type_ids[t]
            for t in candidate_titles
            if t in ctx.extended_metadata_type_ids
        ),
        None,
    )
    plan = MetadataPlan(type_title=type_title, type_id=type_id)
    if type_id is None:
        return plan

    def attributes_of(some_type: str) -> dict[str, tuple[str | None, str]]:
        cache = ctx.extended_metadata_attribute_cache
        if some_type not in cache:
            cache[some_type] = ctx.client.extended_metadata_attributes(some_type)
        return cache[some_type]

    groups = config.extended_metadata_groups or {}
    # SEEK's own record attributes (an Assay's class and type) are sent on
    # the record, not as metadata beside it.
    record = SEEK_RECORD_ATTRIBUTES.get(level or "", frozenset())
    metadata_fields = {
        f.name for f in entity.fields if is_seek_attribute(f) and f.name not in record
    }
    for name, value in values.items():
        # Identity and description fields are the record itself (its title,
        # its description), not metadata attributes beside it.
        if name not in metadata_fields or value in (None, "", [], {}):
            continue
        target = _metadata_target(attributes_of, type_id, groups, name)
        if target is None:
            plan.unknown.append(name)
            continue
        nested, attribute, info = target
        if info[1] == REGISTERED_DATA_FILE:
            plan.files.append((nested, attribute, name, value))
        elif info[1].startswith("Registered"):
            # A "Registered ..." attribute holds a reference to a SEEK record
            # (a sample, a strain), which no plain value can fill.
            plan.references.append(name)
        elif nested is None:
            plan.values[attribute] = value
        else:
            plan.values.setdefault(nested, {})[attribute] = value
    return plan


def extended_metadata_for(
    ctx: SyncContext, node: Any, values: Mapping[str, Any]
) -> tuple[str, dict[str, Any]] | None:
    """The (type id, values) an Investigation/Study/Assay node pushes as metadata.

    Registers each Registered Data file value as a SEEK DataFile, so call it
    only for a record being created. Fields the type has no attribute for are
    reported rather than dropped silently; a type the instance does not have is
    an error, since the values cannot land.
    """
    plan = plan_extended_metadata(ctx, node, values)
    if plan is None:
        return None
    if plan.type_id is None:
        ctx.result.errors.append(
            (
                node.id,
                f"no Extended Metadata Type titled {plan.type_title!r} on this SEEK "
                "— an administrator installs it, then re-run",
            )
        )
        return None
    data = plan.values
    for nested, attribute, name, value in plan.files:
        file_id = registered_data_file(ctx, node.id, value, name)
        if file_id is not None:
            (data if nested is None else data.setdefault(nested, {}))[attribute] = (
                file_id
            )
    note_metadata_gaps(ctx, node.id, plan)
    return plan.type_id, data


def note_metadata_gaps(ctx: SyncContext, node_id: str, plan: MetadataPlan) -> None:
    """Report the values an Extended Metadata Type could not take."""
    if plan.unknown:
        ctx.result.notes.append(
            (
                node_id,
                f"{plan.type_title!r} has no attribute for: "
                + ", ".join(sorted(plan.unknown)),
            )
        )
    if plan.references:
        ctx.result.notes.append(
            (
                node_id,
                f"{plan.type_title!r} holds a reference to a SEEK record, not a "
                "value, for: " + ", ".join(sorted(plan.references)) + " — not sent",
            )
        )
