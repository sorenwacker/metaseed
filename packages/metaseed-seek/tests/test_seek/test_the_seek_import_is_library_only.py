"""``import_from_seek`` is a library call only, by decision (#837, review R079).

A capability only a library call reaches is unfinished unless that is stated.
This holds the statement and the code together: wiring the import into a page,
command or tool fails here until the documentation says it is offered, and the
statement cannot be dropped while nothing offers it.
"""

from __future__ import annotations

import ast
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[4]
_PAGE = _ROOT / "docs" / "architecture" / "seek-export.md"
_HOME = {
    Path("packages/metaseed-seek/src/metaseed/seek/importer.py"),
    Path("packages/metaseed-seek/src/metaseed/seek/__init__.py"),
}
_STATEMENT = "**A library call only.**"


def _reaching_the_import() -> list[str]:
    sources = [
        *(_ROOT / "src").rglob("*.py"),
        *(_ROOT / "packages").glob("*/src/**/*.py"),
    ]
    found = []
    for path in sources:
        relative = path.relative_to(_ROOT)
        if relative in _HOME:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            named = (
                (isinstance(node, ast.Name) and node.id == "import_from_seek")
                or (isinstance(node, ast.alias) and node.name == "import_from_seek")
                or (isinstance(node, ast.Attribute) and node.attr == "import_from_seek")
            )
            if named:
                found.append(f"{relative}:{getattr(node, 'lineno', 0)}")
    return sorted(found)


def test_the_documentation_says_the_import_is_library_only() -> None:
    assert _STATEMENT in _PAGE.read_text(encoding="utf-8")


def test_nothing_offers_the_import_while_the_documentation_says_so() -> None:
    assert _reaching_the_import() == []
