"""Nothing outside the engine and the client reads their private members (ADR 008, #484).

The facade is scanned too: since step 4 it is built on the client, as any host is.

A host that reads ``facade._instances`` or ``helper._spec`` depends on how the
engine stores a dataset, which no contract describes, and bypasses the copies
the client makes so that a caller cannot change what the engine validates
against. The public members cover every such read.

Python has no static types to scan by, so the scan goes by the names the code
holds an engine object under: an attribute starting with one underscore, read
on ``facade``, ``graph``, ``client``, ``helper`` or a name ending in
``_facade``, ``_graph``, ``_client`` or ``_helper``, or on an attribute of
that name (``state.facade._spec``).
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed"
#: The layers whose own members these are (ADR 008).
OWNERS = ("engine", "api")
HOLDERS = ("facade", "graph", "client", "helper")


def _holds_an_engine_object(node: ast.expr) -> bool:
    name = (
        node.id
        if isinstance(node, ast.Name)
        else node.attr
        if isinstance(node, ast.Attribute)
        else ""
    )
    return name in HOLDERS or name.endswith(tuple(f"_{h}" for h in HOLDERS))


def _private_reads(source: str) -> list[str]:
    """``line: .name`` of each private member read on an engine object."""
    return [
        f"{node.lineno}: .{node.attr}"
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and node.attr.startswith("_")
        and not node.attr.startswith("__")
        and _holds_an_engine_object(node.value)
    ]


def test_no_module_reads_a_private_engine_member() -> None:
    hits = [
        f"{path.relative_to(SRC)}:{hit}"
        for path in sorted(SRC.rglob("*.py"))
        if path.relative_to(SRC).parts[0] not in OWNERS
        for hit in _private_reads(path.read_text(encoding="utf-8"))
    ]

    assert not hits, "use the client's or the helper's public members:\n" + "\n".join(
        hits
    )


def test_the_scan_sees_a_private_read_and_not_an_own_member() -> None:
    source = "def f(self, state):\n    self._cache = 1\n    return state.facade._spec\n"

    assert _private_reads(source) == ["3: ._spec"]
