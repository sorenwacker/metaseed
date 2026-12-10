"""The assay streams the sync places Assays in.

A stream is a line of Assays chained by their Sample Types (``chain_stream``
picks or makes the one a chain goes in). A profile can also declare one: an
Assay record whose ``assay_class`` is STREAM. SEEK builds no Sample Type for a
stream and answers a stream sent with Sample Type fields with a 500 (#498), so
such a record is made a bare stream, the Assays nested under it go in it, and
a material nested directly under it, which has no Sample Type to go in, is
reported as skipped. See docs/guides/seek-ready-profiles.md (the
``assay_class`` paragraph).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from metaseed.seek.context import SyncContext
from metaseed.seek.metadata import extended_metadata_for
from metaseed.seek.payloads import ASSAY_CLASS_IDS


def place_profile_stream(
    ctx: SyncContext, node: Any, title: str, study_id: str, values: Mapping[str, Any]
) -> str:
    """Reuse or create the assay stream an Assay record with class STREAM is.

    Args:
        ctx: The sync's state.
        node: The Assay record's node.
        title: The record's title, which names the stream.
        study_id: The SEEK Study the stream belongs to.
        values: The record's values, for its Extended Metadata.

    Returns:
        The SEEK id of the stream.
    """
    stream_id = ctx.client.find_assay_id_by_title(title, study_id=study_id)
    if stream_id is not None:
        ctx.result.reused[node.id] = stream_id
    else:
        stream_id = ctx.client.create_isa_assay(
            title=title,
            study_id=study_id,
            assay_class_id=ASSAY_CLASS_IDS["STREAM"],
            extended_metadata=extended_metadata_for(ctx, node, values),
        )
    ctx.profile_streams.add(stream_id)
    ctx.result.assay_streams[f"{study_id}/{title}"] = stream_id
    return stream_id


def profile_stream_of(ctx: SyncContext, parent_assay_id: str | None) -> str | None:
    """The parent's SEEK id when the parent is a profile-declared stream, else None."""
    return parent_assay_id if parent_assay_id in ctx.profile_streams else None


def skipped_under_stream(ctx: SyncContext, node: Any, assay_id: str | None) -> bool:
    """Record a sample whose Assay is a stream as skipped; say whether it was."""
    if assay_id not in ctx.profile_streams:
        return False
    ctx.result.skipped.append(
        (
            node.id,
            f"{node.entity_type} sits directly under an assay stream, which holds "
            "no samples; nest it under one of the stream's Assays",
        )
    )
    return True


def _study_stream_title(ctx: SyncContext, study_id: str) -> str:
    return f"{ctx.study_titles.get(study_id, study_id)} - stream"


def _held_study_stream(ctx: SyncContext, study_id: str) -> str | None:
    """The id of the Study's stream on the instance, if an earlier push made it."""
    title = _study_stream_title(ctx, study_id)
    return ctx.client.find_assay_id_by_title(title, study_id=study_id)


def _study_stream_free(ctx: SyncContext, study_id: str) -> bool:
    """Whether the Study's stream can take a new chain.

    The stream is made only when an Assay goes in it, so one that exists holds
    a chain: on a re-push, the reused Assays of the first push (#545).
    """
    if study_id in ctx.study_stream_taken:
        return False
    held = ctx.study_stream.get(study_id) or _held_study_stream(ctx, study_id)
    if held is None:
        return True
    ctx.study_stream[study_id] = held
    ctx.study_stream_taken.add(study_id)
    return False


def chain_stream(
    ctx: SyncContext,
    title: str,
    study_id: str,
    k: int,
    chain: list[str],
    parent_stream: str | None,
) -> str | None:
    """The stream the ``k``-th chain of a profile Assay goes in.

    SEEK splices an assay whose input type another assay in the stream already
    takes in FRONT of that assay: a stream is a line, never a branch. The
    enclosing stream -- the profile-declared one the Assay is nested in, else
    the Study's -- carries the first chain placed in it; every other chain (a
    second chain under this Assay, or another Assay of the same Study) is its
    own stream.
    """
    if k == 0 and (parent_stream is not None or _study_stream_free(ctx, study_id)):
        stream_id = parent_stream or study_stream(ctx, study_id)
    else:
        stream_title = f"{title} - {chain[0]} stream" if k > 0 else f"{title} - stream"
        stream_id = ctx.client.create_isa_assay(
            title=stream_title,
            study_id=study_id,
            assay_class_id=ASSAY_CLASS_IDS["STREAM"],
        )
        ctx.result.assay_streams[f"{study_id}/{title}/{chain[0]}"] = stream_id
    if parent_stream is None:
        ctx.study_stream_taken.add(study_id)
    return stream_id


def study_stream(ctx: SyncContext, study_id: str) -> str:
    """The Study's own stream, found by title or created on first need.

    Made only when an Assay goes in it: SEEK's ISA exporter reads the samples
    of every stream's first assay, so a Study holding an empty stream cannot
    be exported. A Study whose stream was deleted (its assays with it) gets it
    back here, because an assay created outside a stream makes SEEK fail with
    a 500.

    Args:
        ctx: The sync's state.
        study_id: The SEEK Study.

    Returns:
        The SEEK id of the Study's stream.
    """
    if study_id in ctx.study_stream:
        return ctx.study_stream[study_id]
    stream_id = _held_study_stream(ctx, study_id)
    title = _study_stream_title(ctx, study_id)
    if stream_id is None:
        stream_id = ctx.client.create_isa_assay(
            title=title,
            study_id=study_id,
            assay_class_id=ASSAY_CLASS_IDS["STREAM"],
        )
    ctx.study_stream[study_id] = stream_id
    ctx.result.assay_streams[study_id] = stream_id
    return stream_id
