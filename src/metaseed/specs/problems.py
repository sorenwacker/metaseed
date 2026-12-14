"""What is wrong with a specification, in its author's terms.

One line per validation error, located by entity and field name
(``Agent.agent_type: ...``) rather than by list index
(``entities.Agent.fields.1``). The loader, the save check and the field-marker
check all report through here; metaseed-hub kept its own copy of this
formatting for its Repair page (#540).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import ValidationError


def _where(loc: Sequence[Any], data: Any) -> str:
    """``loc`` as a readable path: entities by name, fields by their ``name``."""
    parts: list[str] = []
    node = data
    for index, segment in enumerate(loc):
        if index == 0 and segment == "entities":
            node = node.get(segment) if isinstance(node, Mapping) else None
            continue
        if isinstance(segment, int) and parts and parts[-1] == "fields":
            item = (
                node[segment]
                if isinstance(node, list) and segment < len(node)
                else None
            )
            name = item.get("name") if isinstance(item, Mapping) else None
            parts[-1] = str(name) if name else f"fields.{segment}"
            node = item
            continue
        parts.append(str(segment))
        node = node.get(segment) if isinstance(node, Mapping) else None
    return ".".join(parts)


def validation_problems(error: ValidationError, data: Any) -> list[str]:
    """One ``place: message`` line per error of ``error``.

    Args:
        error: The error validating ``data`` raised.
        data: What was validated, used to name the fields the error locates
            by index.

    Returns:
        The problems, in the order validation found them.
    """
    problems = []
    for detail in error.errors():
        message = str(detail.get("msg", "")).removeprefix("Value error, ")
        where = _where(detail.get("loc", ()), data)
        problems.append(f"{where}: {message}" if where else message)
    return problems
