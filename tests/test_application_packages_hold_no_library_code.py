"""Library code does not live in an application package (#791).

A module under ``metaseed.ui``, ``metaseed.cli`` or ``metaseed.agent`` that uses
none of its application's frameworks and nothing else of that application, yet
is imported by another application, a plugin or the hub, is library code: a
consumer reaching it has to import an application to get it, which is how the
CLI came to import the MCP package for extraction and the hub the web interface
for the workbook reader. See docs/architecture/overview.md.
"""

from __future__ import annotations

import ast
from pathlib import Path

from tests.hub_contract import HUB_IMPORTS

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"

APPLICATIONS = ("metaseed.ui", "metaseed.cli", "metaseed.agent")
FRAMEWORKS = ("fastapi", "starlette", "jinja2", "typer", "click", "mcp", "uvicorn")

KEPT = {
    "metaseed.ui.services.heading_note": (
        "re-export of metaseed.workbook for the hub's current import path; goes "
        "when the hub imports the core's (hub #402)"
    ),
    "metaseed.ui.services.import_excel": (
        "re-export of metaseed.workbook.reader for the hub's current import "
        "path; goes when the hub imports the core's (hub #402)"
    ),
    "metaseed.ui.services.export": (
        "re-export of the workbook writer for the hub's current import path; "
        "goes when the hub imports the core's (hub #402)"
    ),
    "metaseed.agent.mcp.tools.spec_builder": (
        "keeps _status, an alias of SpecBuilder.summary(), for the hub's old "
        "import; goes when the hub calls summary() (hub #404)"
    ),
    "metaseed.ui.state": (
        "re-export of metaseed.session.state for the hub's current import "
        "path; goes when the hub imports the core's (hub #405)"
    ),
}


COMPOSITION_INTERFACES = {
    "metaseed.agent.mcp.context": (
        "MCPContext, the MCP server's injected dependencies; the web interface "
        "composes the MCP server it hosts (ADR 009)"
    ),
}
"""An application's injection point, imported by the application that composes it.

Unlike :data:`KEPT`, these stay: whoever composes an application supplies its
dependencies, so the composer imports the type that declares them.
"""


def _module_name(path: Path, src: Path) -> str:
    parts = path.relative_to(src).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _runtime_imports(path: Path, module: str) -> set[str]:
    """Absolute names ``path`` imports at run time; ``TYPE_CHECKING`` blocks skipped."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    typing_only = {
        id(node)
        for block in ast.walk(tree)
        if isinstance(block, ast.If) and "TYPE_CHECKING" in ast.unparse(block.test)
        for node in ast.walk(block)
    }
    package = module if path.name == "__init__.py" else module.rpartition(".")[0]
    names: set[str] = set()
    for node in ast.walk(tree):
        if id(node) in typing_only:
            continue
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package.split(".")
                anchor = anchor[: len(anchor) - node.level + 1]
                base = ".".join([*anchor, base] if base else anchor)
            names.add(base)
            names |= {f"{base}.{alias.name}" for alias in node.names}
    return names


def library_modules_in_applications(
    src: Path, consumers: dict[str, set[str]]
) -> dict[str, list[str]]:
    """Each application module that is library code, with who imports it.

    Args:
        src: The directory holding the ``metaseed`` package.
        consumers: Outside importers (plugins, the hub) and the names each imports.

    Returns:
        ``{module: [importers]}`` for every module under an application that
        uses no framework and nothing else of its application, yet is imported
        from outside it. A package's ``__init__`` is a namespace and is not
        judged; ``from metaseed.ui import datasets`` names the package as well.
    """
    modules = {
        _module_name(path, src): path for path in (src / "metaseed").rglob("*.py")
    }
    imports = {name: _runtime_imports(path, name) for name, path in modules.items()}
    imports.update(consumers)
    found: dict[str, list[str]] = {}
    for app in APPLICATIONS:
        for name in sorted(
            m
            for m in modules
            if m.startswith(app + ".") and modules[m].name != "__init__.py"
        ):
            own = imports[name]
            if any(i.split(".")[0] in FRAMEWORKS for i in own):
                continue
            if any(
                i.startswith(app + ".") and not (i == name or i.startswith(name + "."))
                for i in own
            ):
                continue
            importers = sorted(
                other
                for other, names in imports.items()
                if not (other == app or other.startswith(app + ".")) and (name in names)
            )
            if importers:
                found[name] = importers
    return found


def _outside_consumers() -> dict[str, set[str]]:
    plugins = {
        f"plugin:{path.relative_to(_ROOT)}": _runtime_imports(path, "")
        for path in (_ROOT / "packages").glob("*/src/**/*.py")
    }
    hub = {
        "hub": {
            name
            for module, names in HUB_IMPORTS.items()
            for name in [module, *(f"{module}.{n}" for n in names)]
        }
    }
    return {**plugins, **hub}


def test_no_application_package_holds_library_code() -> None:
    found = library_modules_in_applications(_SRC, _outside_consumers())

    explained = KEPT.keys() | COMPOSITION_INTERFACES.keys()
    unexplained = {m: who for m, who in found.items() if m not in explained}
    assert unexplained == {}, (
        "Library code in an application package; move it into the core:\n"
        + "\n".join(f"  {m} <- {', '.join(who)}" for m, who in unexplained.items())
    )


def test_every_kept_module_is_still_library_code() -> None:
    """A kept entry that no longer applies is removed, so the list stays true."""
    found = library_modules_in_applications(_SRC, _outside_consumers())

    assert sorted((KEPT.keys() | COMPOSITION_INTERFACES.keys()) - found.keys()) == []


def test_the_gate_finds_library_code_and_spares_an_application_module(
    tmp_path: Path,
) -> None:
    ui = tmp_path / "metaseed" / "ui"
    ui.mkdir(parents=True)
    (tmp_path / "metaseed" / "__init__.py").write_text("")
    (ui / "__init__.py").write_text("")
    (ui / "pure.py").write_text("import json\n")
    (ui / "page.py").write_text("from fastapi import APIRouter\n")
    (ui / "typed.py").write_text(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    from .page import APIRouter\n"
    )
    consumers = {
        "plugin:x": {"metaseed.ui.pure", "metaseed.ui.page", "metaseed.ui.typed"}
    }

    found = library_modules_in_applications(tmp_path, consumers)

    assert found == {
        "metaseed.ui.pure": ["plugin:x"],
        "metaseed.ui.typed": ["plugin:x"],
    }
