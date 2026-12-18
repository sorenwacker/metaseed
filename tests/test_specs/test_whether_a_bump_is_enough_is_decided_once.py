"""Whether a declared bump is enough is decided in one place (#768).

The MCP ``spec_compare`` tool ranked bumps with a private table, the hub with a
copy of it, and the comparison report would have needed a third.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from metaseed.specs.versioning import bump_satisfies

_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"


@pytest.mark.parametrize(
    ("declared", "required", "enough"),
    [
        ("major", "major", True),
        ("major", "patch", True),
        ("minor", "major", False),
        ("patch", "minor", False),
        ("none", "none", True),
        ("none", "patch", False),
        ("downgrade", "none", False),
    ],
)
def test_a_bump_is_enough_when_it_is_at_least_the_required_one(
    declared: str, required: str, enough: bool
) -> None:
    assert bump_satisfies(declared, required) is enough


def test_no_module_ranks_bumps_itself() -> None:
    home = _SRC / "specs" / "versioning.py"
    found = sorted(
        f"{path.relative_to(_SRC)}:{node.lineno}"
        for path in _SRC.rglob("*.py")
        if path != home
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Dict)
        and {"major", "minor", "patch"}
        <= {k.value for k in node.keys if isinstance(k, ast.Constant)}
    )
    assert found == []
