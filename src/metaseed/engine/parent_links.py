"""A record's parent link, set from the record it sits under (#879).

A parent link is a single-valued reference to the type a record is nested
under (:meth:`metaseed.engine.helper.EntityHelper.parent_links`). The tree
decides a record's parent; the link mirrors it. A value the link held that the
parent contradicts is replaced, and on a load the replacement is reported.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["ParentLinkReplaced", "RelinkSink", "log_replaced_link"]


@dataclass(frozen=True)
class ParentLinkReplaced:
    """A parent link whose value was replaced by the parent's.

    Attributes:
        entity_type: The record's type, e.g. ``Study``.
        record: What names the record: its identifier, else its label.
        field: The parent link, e.g. ``investigation_id``.
        old: The value it held.
        new: The parent's value it holds now.
    """

    entity_type: str
    record: str
    field: str
    old: Any
    new: Any

    def __str__(self) -> str:
        return (
            f"{self.entity_type} {self.record}: {self.field} {self.old} "
            f"replaced by {self.new}, the record that holds it"
        )


#: Receives each parent link a load replaced.
RelinkSink = Callable[[ParentLinkReplaced], None]


def log_replaced_link(replaced: ParentLinkReplaced) -> None:
    """The sink of a load whose caller passed none: the replacement is logged."""
    logger.warning("%s", replaced)
