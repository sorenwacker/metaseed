"""Wording shared by the messages metaseed shows people.

The web interface, the command line and the API all write counts; one helper
keeps them in agreement with their noun (docs/architecture/ui-helpers.md). The
templates' ``count`` macro and the scripts' ``countOf`` do the same.
"""

from __future__ import annotations


def count_of(n: int, singular: str, plural: str | None = None) -> str:
    """A count with its noun in the number it needs.

    Args:
        n: The count.
        singular: The noun for one, e.g. ``"entity"``.
        plural: The noun for any other number; ``singular`` with an ``s``
            when not given.

    Returns:
        ``"1 entity"``, ``"2 entities"``.
    """
    return f"{n} {singular if n == 1 else (plural or singular + 's')}"
