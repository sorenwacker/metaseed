"""Public API and modularity guarantees (issue #71, ADR 004).

Two promises consumers rely on:

- ``metaseed.list_profiles()`` is a public entry point.
- The reusable tools import WITHOUT the web app. A downstream consumer embeds
  the specs, models, facade and validators headlessly; it should not pay for
  FastAPI, and a core module should not be able to reach into the UI's session.

The gate is in two parts because neither half sees what the other does. The AST
scan finds an import wherever it is written -- inside a function body or a
``TYPE_CHECKING`` block, where an import-graph linter never looks -- which is
how ``cli/migrate.py`` and ``repositories/memory.py`` acquired their edges. The
fresh-interpreter checks find transitive leaks, which no AST scan can see: the
cost of ``cli/migrate.py``'s one import was the whole FastAPI app, three
packages away.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SRC_ROOT = Path(__file__).resolve().parent.parent / "src" / "metaseed"

#: Modules outside ``metaseed.ui`` that may import ``metaseed.ui``, with the
#: reason each is a deliberate seam rather than a leak. Any other module fails
#: the gate. Keep this list short: every entry is a place the dependency
#: direction is inverted on purpose.
ALLOWED_UI_IMPORTERS = {
    # `metaseed ui` launches the web app; that is what the command is for. The
    # import stays inside the command body so the other CLI commands (and
    # `metaseed --help`) do not load FastAPI.
    "cli/app.py": "the CLI command that starts the web app",
}

#: Packages a consumer imports for the tools alone. Each is loaded in a fresh
#: interpreter and must leave the web stack out of ``sys.modules``.
HEADLESS_MODULES = [
    "metaseed",
    "metaseed.specs",
    "metaseed.facade",
    "metaseed.validators",
    "metaseed.models",
    "metaseed.dcat",
    "metaseed.api.client",
    "metaseed.repositories",
    "metaseed.forms",
    "metaseed.cli.migrate",
    "metaseed.workbook",
    "metaseed.workbook.reader",
    "metaseed.examples",
    "metaseed.extraction",
    # The editing session the web interface, the MCP server and the hub share
    # (ADR 009, #795).
    "metaseed.session.state",
    # Where a host such as metaseed-hub finds the packaged templates and static
    # files (#849).
    "metaseed.ui_assets",
    "metaseed.session.spec_builder",
    "metaseed.session.datasets",
    "metaseed.session.dataset_manager",
    "metaseed.session.entities",
]

_WEB_MODULES = ("fastapi", "starlette", "metaseed.ui", "metaseed.ui.app")


def _ui_imports_in(source: str, label: str) -> list[str]:
    """Collect ``metaseed.ui`` imports anywhere in ``source``.

    Walks the full AST, so imports nested inside functions or ``TYPE_CHECKING``
    blocks are found as well.

    Args:
        source: Python source to scan.
        label: Name to prefix each hit with (the module's path).

    Returns:
        ``"<label>:<line>: <statement>"`` for each hit.
    """
    hits: list[str] = []
    tree = ast.parse(source)
    relative = label
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            hits.extend(
                f"{relative}:{node.lineno}: import {alias.name}"
                for alias in node.names
                if alias.name == "metaseed.ui" or alias.name.startswith("metaseed.ui.")
            )
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            module = node.module or ""
            if module == "metaseed.ui" or module.startswith("metaseed.ui."):
                names = ", ".join(alias.name for alias in node.names)
                hits.append(f"{relative}:{node.lineno}: from {module} import {names}")
    return hits


def _ui_imports(path: Path) -> list[str]:
    """``_ui_imports_in`` for a file, labelled by its path under src/metaseed."""
    return _ui_imports_in(
        path.read_text(encoding="utf-8"), path.relative_to(SRC_ROOT).as_posix()
    )


def _core_modules() -> list[Path]:
    """Every module under ``src/metaseed`` that is not part of the web app."""
    return sorted(
        path
        for path in SRC_ROOT.rglob("*.py")
        if path.relative_to(SRC_ROOT).parts[0] != "ui"
    )


def _loaded_web_modules(import_stmt: str) -> list[str]:
    """Run ``import_stmt`` in a fresh interpreter; return any web modules loaded."""
    code = (
        f"{import_stmt}\n"
        "import sys\n"
        f"web = {_WEB_MODULES!r}\n"
        "print(','.join(m for m in web if m in sys.modules))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    loaded = result.stdout.strip()
    return loaded.split(",") if loaded else []


def test_no_core_module_imports_the_web_app() -> None:
    """Nothing outside ``metaseed.ui`` imports ``metaseed.ui``, bar the seams."""
    offenders: list[str] = []
    for path in _core_modules():
        relative = path.relative_to(SRC_ROOT).as_posix()
        if relative in ALLOWED_UI_IMPORTERS:
            continue
        offenders.extend(_ui_imports(path))

    allowed = "\n".join(
        f"  {name} -- {why}" for name, why in ALLOWED_UI_IMPORTERS.items()
    )
    assert not offenders, (
        "the core must not import the web app (ADR 004); move the shared part "
        "down into the core or route it through a declared seam:\n"
        + "\n".join(offenders)
        + f"\nDeclared seams:\n{allowed}"
    )


def test_each_declared_seam_still_exists_and_uses_its_exemption() -> None:
    """An exemption nobody needs is an exemption that should be deleted."""
    for relative, why in ALLOWED_UI_IMPORTERS.items():
        path = SRC_ROOT / relative
        assert path.is_file(), f"{relative} is exempt but does not exist ({why})"
        assert _ui_imports(path), (
            f"{relative} is exempt from the metaseed.ui ban but imports nothing "
            "from it; remove the exemption"
        )


def test_the_gate_sees_an_import_hidden_in_a_function_body() -> None:
    """The dodge the gate exists for: an import a linter cannot see."""
    source = """
def migrate_all_datasets():
    from metaseed.ui.datasets import get_datasets_dir

    return get_datasets_dir()
"""

    assert _ui_imports_in(source, "probe.py") == [
        "probe.py:3: from metaseed.ui.datasets import get_datasets_dir"
    ]


def test_the_gate_sees_a_type_checking_import() -> None:
    """A type-only import still names the UI from the core."""
    source = """
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from metaseed.ui.state import AppState
"""

    assert _ui_imports_in(source, "probe.py") == [
        "probe.py:5: from metaseed.ui.state import AppState"
    ]


@pytest.mark.parametrize("module", HEADLESS_MODULES)
def test_module_imports_without_the_web_stack(module: str) -> None:
    """Importing the tools must not load FastAPI, Starlette or the UI."""
    loaded = _loaded_web_modules(f"import {module}")
    assert loaded == [], f"importing {module} loaded {', '.join(loaded)}"


def test_the_mcp_host_does_not_construct_the_web_app() -> None:
    """The MCP server holds a UI session without starting a web server.

    ``starlette`` is not checked here: ``mcp.server.fastmcp`` imports it, so it
    arrives with the MCP SDK rather than through a metaseed edge.
    """
    loaded = _loaded_web_modules("import metaseed.agent.mcp.server")
    assert "fastapi" not in loaded, "the MCP server pulled in FastAPI"
    assert "metaseed.ui.app" not in loaded, "the MCP server built the web app"


def test_list_profiles_is_public_and_lists_builtins() -> None:
    import metaseed

    profiles = metaseed.list_profiles()
    assert isinstance(profiles, list)
    assert "miappe" in profiles
    assert "list_profiles" in metaseed.__all__


def test_the_default_session_saves_through_its_own_factory() -> None:
    """An edit's auto-save writes to the repository the session's tools use (#695).

    The callback once looked the save up in ``metaseed.ui.datasets``, which
    found its factory in a context variable; the session's dataset tools used
    the session's own, so the two could write to different repositories.
    """
    from metaseed.agent.mcp import context as context_module

    context_module.clear_context()
    try:
        context = context_module.resolve_default_context()
        context.state.add_node(
            "Investigation",
            {"unique_id": "test-saved", "title": "Saved"},
            skip_validation=True,
        )
        repository = context.get_entity_service().repository
        repository._on_change(context.state)  # type: ignore[misc]
        assert context.dataset_factory.sync_repo.exists("test-saved")
    finally:
        context_module.clear_context()


def _runtime_openpyxl_imports_in(source: str, label: str) -> list[str]:
    """Collect openpyxl imports that run when ``source`` is imported or called.

    An import under ``if TYPE_CHECKING:`` names a type and runs nothing, so it
    is not a use of the workbook format; every other import is, wherever it is
    written.

    Args:
        source: Python source to scan.
        label: Name to prefix each hit with (the module's path).

    Returns:
        ``"<label>:<line>"`` for each hit.
    """
    tree = ast.parse(source)
    type_only = {
        id(inner)
        for node in ast.walk(tree)
        if isinstance(node, ast.If) and ast.unparse(node.test).endswith("TYPE_CHECKING")
        for statement in node.body
        for inner in ast.walk(statement)
    }
    hits = []
    for node in ast.walk(tree):
        if id(node) in type_only:
            continue
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module or ""]
        else:
            continue
        if any(name == "openpyxl" or name.startswith("openpyxl.") for name in names):
            hits.append(f"{label}:{node.lineno}")
    return hits


def test_the_openpyxl_gate_tells_a_use_from_a_type() -> None:
    """A run-time import is a use of the format; a type-checking one is not."""
    source = """
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from openpyxl import Workbook

def read(raw):
    from openpyxl import load_workbook

    return load_workbook(raw)
"""

    assert _runtime_openpyxl_imports_in(source, "probe.py") == ["probe.py:8"]


def test_the_web_interface_leaves_the_workbook_format_to_the_core() -> None:
    """The workbook format is read and written in ``metaseed.workbook`` only (#791).

    The writer moved to the core so the command line writes the web interface's
    file; the reader stayed in ``metaseed.ui``, where the hub had to reach
    across the web package to import it. A web module importing openpyxl at
    run time is the format growing a second home.
    """
    hits = [
        hit
        for path in sorted((SRC_ROOT / "ui").rglob("*.py"))
        for hit in _runtime_openpyxl_imports_in(
            path.read_text(encoding="utf-8"), path.relative_to(SRC_ROOT).as_posix()
        )
    ]

    assert hits == [], f"web modules read or write workbooks themselves: {hits}"


def test_extraction_loads_no_application() -> None:
    """The extraction library imports neither the MCP server nor the CLI (#791)."""
    code = (
        "import metaseed.extraction, sys\n"
        "apps = ('metaseed.agent', 'metaseed.cli', 'metaseed.ui', 'mcp')\n"
        "print(','.join(m for m in apps if m in sys.modules))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""


def test_the_agent_package_holds_only_the_mcp_server() -> None:
    """Library code beside the MCP server made the CLI import an application (#791)."""
    agent = SRC_ROOT / "agent"
    beside_the_server = sorted(
        p.name
        for p in agent.iterdir()
        if p.name not in {"__init__.py", "mcp", "__pycache__"}
    )
    assert beside_the_server == []


def _imports_of(prefix: str, path: Path) -> list[str]:
    """Where ``path`` imports ``prefix`` or a module under it, anywhere in the file."""
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module or ""]
        found.extend(
            f"{path.relative_to(SRC_ROOT).as_posix()}:{node.lineno}: {name}"
            for name in names
            if name == prefix or name.startswith(prefix + ".")
        )
    return found


#: The packages that compose ``metaseed.web``'s elements (ADR 010).
_WEB_COMPOSERS = ("ui", "web")


def test_only_an_application_imports_the_reusable_web_elements() -> None:
    """The core does not import ``metaseed.web``; ADR 004 holds for it as for the UI."""
    offenders = [
        hit
        for path in sorted(SRC_ROOT.rglob("*.py"))
        if path.relative_to(SRC_ROOT).parts[0] not in _WEB_COMPOSERS
        for hit in _imports_of("metaseed.web", path)
    ]

    assert offenders == [], "\n".join(offenders)


@pytest.mark.parametrize(
    "application", ["metaseed.ui", "metaseed.cli", "metaseed.agent"]
)
def test_the_reusable_web_elements_import_no_application(application: str) -> None:
    """An application composes ``metaseed.web``, never the other way round (ADR 010)."""
    offenders = [
        hit
        for path in sorted((SRC_ROOT / "web").rglob("*.py"))
        for hit in _imports_of(application, path)
    ]

    assert (SRC_ROOT / "web").is_dir()
    assert offenders == [], "\n".join(offenders)
