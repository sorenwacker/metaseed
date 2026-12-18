"""What the caller holds on the hub is decided once (#834, review R088).

``metaseed hub profiles``, the web page's profile panel and ``unpublish`` each
chose the caller's entry themselves, with three defaults for an entry the hub
did not mark ``mine``; the push message and the collaboration's short name were
written twice.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from metaseed.hub.profiles import (
    ProfilePushOutcome,
    caller_entries,
    short_audience,
)

_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"
_HOME = _SRC / "hub" / "profiles.py"


def test_the_caller_s_publication_outranks_their_draft() -> None:
    listed = [
        {"name": "p", "version": "1.0", "visibility": "draft", "mine": True},
        {"name": "p", "version": "1.0", "visibility": "published", "mine": True},
        {"name": "q", "version": "1.0", "visibility": "published", "mine": False},
    ]

    held = caller_entries(listed)

    assert held[("p", "1.0")]["visibility"] == "published"
    assert ("q", "1.0") not in held


def test_an_entry_the_hub_does_not_mark_is_not_the_caller_s() -> None:
    assert caller_entries([{"name": "p", "version": "1.0"}]) == {}


def test_the_push_is_worded_once() -> None:
    outcome = ProfilePushOutcome(
        kind="published",
        content_hash="a" * 64,
        visibility="published",
        audience="urn:mace:surf.nl:sram:group:cropxr",
    )

    assert outcome.message("p", "1.0", "https://hub.test") == (
        "Published p 1.0 on https://hub.test for cropxr (content hash aaaaaaaaaaaa)."
    )
    assert short_audience(None) == "everyone"


def _reads_mine(node: ast.AST) -> bool:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        first = node.args[0] if node.args else None
        return (
            node.func.attr == "get"
            and isinstance(first, ast.Constant)
            and first.value == "mine"
        )
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.slice, ast.Constant)
        and node.slice.value == "mine"
    )


def _spells_the_prefix(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and re.search(r"sram:group:$", node.value) is not None
    )


def test_nothing_else_reads_mine_or_spells_the_prefix() -> None:
    found = sorted(
        f"{path.relative_to(_SRC)}:{node.lineno}"  # type: ignore[attr-defined]
        for path in _SRC.rglob("*.py")
        if path != _HOME
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if _reads_mine(node) or _spells_the_prefix(node)
    )
    assert found == []
