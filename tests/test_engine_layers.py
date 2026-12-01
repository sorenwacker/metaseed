"""The engine sits below the client and the conveniences (ADR 008, #484).

``metaseed.engine`` holds the entities of one dataset: the store, the links,
the tree and graph views and document loading. ``MetaseedClient`` is built on
it and ``ProfileFacade`` on the client, so the engine imports neither, nor any
host: a dependency pointing up would let a host's needs shape the engine.
"""

from __future__ import annotations

import ast
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "src" / "metaseed" / "engine"
#: Packages above the engine.
ABOVE = (
    "metaseed.facade",
    "metaseed.api",
    "metaseed.ui",
    "metaseed.agent",
    "metaseed.cli",
)
#: The public exceptions: defined beside the client because they are public,
#: and raised by the engine so a caller gets them whichever layer it reached.
ALLOWED = {"metaseed.api.errors"}


def _upward_imports(path: Path) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module or ""]
        hits += [
            f"{path.name}:{node.lineno}: {name}"
            for name in names
            if name not in ALLOWED
            and any(name == p or name.startswith(f"{p}.") for p in ABOVE)
        ]
    return hits


def test_the_engine_holds_the_entity_graph_and_its_parts() -> None:
    modules = {p.stem for p in ENGINE.glob("*.py")}

    assert {
        "entity_graph",
        "store",
        "linking",
        "children",
        "views",
        "documents",
        "node",
    } <= modules


def test_the_engine_imports_nothing_above_it() -> None:
    hits = [
        hit for path in sorted(ENGINE.rglob("*.py")) for hit in _upward_imports(path)
    ]

    assert hits == []
