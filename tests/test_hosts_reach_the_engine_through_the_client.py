"""The hosts reach a dataset's records through the client (ADR 008, step 3, #484).

The web interface, the editing session, the MCP server, the CLI, the
repositories, the workbook and the plugins once used ``ProfileFacade`` as the
engine: they asked it for an ``EntityHelper`` and handed the engine's own
models around, so the client's promises (immutable results, only
``MetaseedError``) held for nobody but library callers. Each now goes through
``MetaseedClient``. This fails when a host imports the engine, asks for an
``EntityHelper``, uses ``ProfileFacade`` or reads a ``facade`` attribute.
``metaseed.facade`` is a host too since step 4 built it on the client; its own
modules and the package root may name ``ProfileFacade``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SOURCES = [REPO / "src" / "metaseed", *sorted(REPO.glob("packages/*/src/metaseed"))]
#: The layers that are the engine and the client.
EXEMPT = {
    REPO / "src" / "metaseed" / "engine",
    REPO / "src" / "metaseed" / "api",
}
#: Where ``ProfileFacade`` may be named: its own package, and the package root,
#: which re-exports it for notebooks.
FACADE = REPO / "src" / "metaseed" / "facade"
REEXPORT = REPO / "src" / "metaseed" / "__init__.py"


def _host_modules() -> list[Path]:
    return [
        path
        for source in SOURCES
        for path in sorted(source.rglob("*.py"))
        if not any(path.is_relative_to(exempt) for exempt in EXEMPT)
    ]


def _reaches_past_the_client(path: Path) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module or ""]
        hits += [
            f"{node.lineno}: imports {name}"
            for name in names
            if name == "metaseed.engine" or name.startswith("metaseed.engine.")
        ]
        if isinstance(node, ast.Attribute) and node.attr in {
            "get_helper",
            "require_helper",
            "facade",
            "from_facade",
        }:
            hits.append(f"{node.lineno}: .{node.attr}")
        names_the_facade = path == REEXPORT or path.is_relative_to(FACADE)
        if isinstance(node, ast.Name | ast.alias) and not names_the_facade:
            name = node.id if isinstance(node, ast.Name) else node.name
            if name == "ProfileFacade":
                hits.append(f"{node.lineno}: ProfileFacade")
    return hits


@pytest.mark.parametrize(
    "module", _host_modules(), ids=lambda path: str(path.relative_to(REPO))
)
def test_a_host_goes_through_the_client(module: Path) -> None:
    hits = _reaches_past_the_client(module)

    assert hits == [], (
        f"{module.relative_to(REPO)} reaches past MetaseedClient at {hits}; use the "
        "client's contracts (docs/architecture/decisions/008-engine-behind-the-client.md)"
    )
