"""The one walk over a record and the records nested in it.

Every validator that descends into nested records walks them here:
``metaseed.validate()``, ``DatasetValidator`` (``metaseed check``) for its
per-record checks, identifiers, references and uniqueness. Two walks had
grown apart before -- one descended into a single nested entity and the other
did not -- so a record's children were checked by one entry point and not
another (#727).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from metaseed.specs.loader import SpecLoadError
from metaseed.utils import to_snake_case
from metaseed.validators.base import ValidationError

#: What a visitor is called with: the record, its entity type, and its path
#: from the root (``studies[0].observation_units[2]``; empty for the root).
Visitor = Callable[[dict[str, Any], str, str], None]


def walk_records(
    data: dict[str, Any],
    entity_type: str,
    spec_of: Callable[[str], Any],
    visitor: Visitor,
    path: str = "",
) -> None:
    """Call ``visitor`` on ``data`` and on every record nested in it, parents first.

    A record is nested in a field whose spec names an entity in ``items``: a
    ``list`` field holds several, an ``entity`` field holds one. A value that
    is not a mapping is no record and is not visited.

    Args:
        data: The record to start from.
        entity_type: Its entity type.
        spec_of: The entity spec of an entity type; raises for a type the
            profile does not define, whose record is then visited but not
            descended into.
        visitor: Called with each record, its entity type and its path.
        path: The path of ``data`` itself.
    """
    visitor(data, entity_type, path)

    try:
        spec = spec_of(entity_type)
    except (FileNotFoundError, KeyError, ValueError, SpecLoadError):
        return

    for field in spec.fields:
        if not field.items:
            continue
        child_type = to_snake_case(field.items)
        if field.type.value == "list":
            items = data.get(field.name, [])
            if not isinstance(items, list):
                continue
            for i, item in enumerate(items):
                if isinstance(item, dict):
                    walk_records(
                        item,
                        child_type,
                        spec_of,
                        visitor,
                        _join(path, f"{field.name}[{i}]"),
                    )
        elif field.type.value == "entity":
            # A child held singly rather than in a list, as Darwin Core nests
            # its Event and its Organism.
            child = data.get(field.name)
            if isinstance(child, dict):
                walk_records(
                    child, child_type, spec_of, visitor, _join(path, field.name)
                )


def at_path(error: ValidationError, path: str) -> ValidationError:
    """``error`` of a nested record, its field named from the root.

    Everything else is carried, ``kind`` included: rebuilding an error to
    prefix its path once dropped what the rule claimed, so every missing field
    arrived as a wrong value.
    """
    return replace(error, field=_join(path, error.field)) if path else error


def _join(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name
