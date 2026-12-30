"""The values a reused Investigation, Study or Assay holds otherwise on SEEK.

A re-push reuses what an earlier push made, found by title, and does not change
it. A description or Extended Metadata value edited in the dataset since then
stayed behind on SEEK without a word; each is now noted under *Values not sent*
with both values, using the comparison a reused Sample is checked with.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.seek.metadata import note_metadata_gaps, plan_extended_metadata
from metaseed.seek.sample_values import value_differences

if TYPE_CHECKING:
    from collections.abc import Mapping

    from metaseed.seek.context import SyncContext

_COLLECTIONS = {
    "Investigation": "investigations",
    "Study": "studies",
    "Assay": "assays",
}


def _flattened(values: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    """A nested type's values under ``<linking attribute>.<attribute>``."""
    flat: dict[str, Any] = {}
    for name, value in values.items():
        if isinstance(value, dict):
            flat.update(_flattened(value, f"{prefix}{name}."))
        else:
            flat[f"{prefix}{name}"] = value
    return flat


def note_values_not_sent(
    ctx: SyncContext,
    node: Any,
    values: Mapping[str, Any],
    *,
    kind: str,
    title: str,
    seek_id: str,
    record: Mapping[str, Any],
) -> None:
    """Note each value creating the record would send that SEEK holds otherwise.

    Args:
        ctx: The sync's state.
        node: The dataset node the reused record was made from.
        values: The node's values, for its Extended Metadata.
        kind: ``Investigation``, ``Study`` or ``Assay``.
        title: The record's title, by which it was found.
        seek_id: The reused record's SEEK id.
        record: The record's own attributes as creating it sends them
            (``description``, a Study's ``experimentalists``, an Assay's
            ``tags``). A value the dataset leaves empty is not compared.
    """
    sent = {name: v for name, v in record.items() if v not in (None, "", [])}
    held = ctx.client.record_attributes(_COLLECTIONS[kind], seek_id)
    on_seek = {name: held.get(name) for name in sent}
    plan = plan_extended_metadata(ctx, node, values)
    if plan is not None and plan.type_id is not None:
        # A Registered Data file value is a URL here and a DataFile id there,
        # and the plan leaves it out, so it is not compared.
        metadata = _flattened(plan.values)
        attribute_map = (held.get("extended_attributes") or {}).get("attribute_map")
        held_metadata = _flattened(attribute_map or {})
        sent.update(metadata)
        on_seek.update({name: held_metadata.get(name) for name in metadata})
        # The values no attribute takes are as absent from SEEK as on the
        # first push, so a re-push reports them too.
        note_metadata_gaps(ctx, node.id, plan)
    for difference in value_differences(on_seek, sent):
        ctx.result.notes.append(
            (
                node.id,
                f"{kind} {title!r} already on SEEK ({kind.lower()} {seek_id}) — "
                f"{difference}",
            )
        )
