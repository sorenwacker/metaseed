"""Whether a sample already placed holds the values of a row of its title (#536).

The sync finds a sample by its Sample Type and title. A row is merged into such
a sample only when the two hold the same values; these helpers say which
values differ.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _comparable(value: Any) -> Any:
    """A value as SEEK and the dataset both spell it, for comparing the two.

    SEEK returns a linked sample as ``{"id": .., "title": ..}`` where the sync
    sent its id, and numbers as numbers where a row may hold their text.
    """
    if value is None or value in ("", []):
        return None
    if isinstance(value, dict):
        return _comparable(value.get("id", value.get("title")))
    if isinstance(value, (list, tuple)):
        return tuple(sorted(str(_comparable(v)) for v in value))
    if isinstance(value, bool):
        return str(value).lower()
    text = str(value).strip()
    try:
        return float(text)
    except ValueError:
        return text


def value_differences(earlier: Mapping[str, Any], row: Mapping[str, Any]) -> list[str]:
    """``field: earlier there, row here`` for each attribute the two hold differently."""
    return [
        f"{name}: {earlier.get(name)!r} there, {row.get(name)!r} here"
        for name in sorted(set(earlier) | set(row))
        if _comparable(earlier.get(name)) != _comparable(row.get(name))
    ]
