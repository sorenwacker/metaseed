"""The hub and the plugins import only what is public or declared (#792).

``metaseed.__all__`` is the public API; ``metaseed.integration_surface``
declares what integrators and plugins may import beyond it, and lists the
imports that exist today but are to go. These tests hold the plugins under
``packages/`` and the hub (as ``tests/hub_contract.py`` records it) to that
declaration, and the declaration to the contract page. See
docs/specification/api-contract.md, *Integration surface*.
"""

from __future__ import annotations

import ast
import importlib
import importlib.util
import inspect
import re
from pathlib import Path

import metaseed
from tests.hub_contract import HUB_IMPORTS

_ROOT = Path(__file__).resolve().parents[1]
_CONTRACT = _ROOT / "docs" / "specification" / "api-contract.md"


def _surface():
    from metaseed import integration_surface

    return integration_surface


def _allowed(module: str, name: str | None) -> bool:
    surface = _surface()
    if module == "metaseed":
        # ``from metaseed import adapters`` imports a declared module by name.
        return (
            name is None
            or name in metaseed.__all__
            or f"metaseed.{name}" in surface.DECLARED
        )
    if module in surface.DECLARED:
        return name is None or name in surface.DECLARED[module]
    if module in surface.PENDING:
        return name is None or name in surface.PENDING[module][0]
    return False


def _own_namespace(path: Path) -> str:
    dist = path.relative_to(_ROOT / "packages").parts[0]
    return "metaseed." + dist.removeprefix("metaseed-").replace("-", "_")


def _plugin_imports() -> list[tuple[str, str, str | None]]:
    """``(file, module, name)`` per metaseed import of a plugin, its own package aside."""
    found = []
    for path in sorted((_ROOT / "packages").glob("*/src/**/*.py")):
        own = _own_namespace(path)
        where = str(path.relative_to(_ROOT))
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                module = node.module
                if module.split(".")[0] != "metaseed" or module == own:
                    continue
                if module.startswith(own + "."):
                    continue
                found.extend((where, module, a.name) for a in node.names)
            elif isinstance(node, ast.Import):
                found.extend(
                    (where, a.name, None)
                    for a in node.names
                    if a.name.split(".")[0] == "metaseed"
                    and not (a.name == own or a.name.startswith(own + "."))
                )
    return found


def test_the_plugins_import_only_what_is_public_or_declared() -> None:
    outside = [
        f"{where}: {module}{'.' + name if name else ''}"
        for where, module, name in _plugin_imports()
        if not _allowed(module, name)
    ]
    assert outside == []


def test_the_hub_imports_only_what_is_public_or_declared() -> None:
    outside = [
        f"{module}.{name}"
        for module, names in HUB_IMPORTS.items()
        for name in names or [None]
        if not _allowed(module, name)
    ]
    assert outside == []


def _declared_and_pending() -> list[tuple[str, str]]:
    surface = _surface()
    return [
        *((m, n) for m, names in surface.DECLARED.items() for n in names),
        *((m, n) for m, (names, _why) in surface.PENDING.items() for n in names),
    ]


def test_every_listed_name_resolves() -> None:
    unresolved = [
        f"{module}.{name}"
        for module, name in _declared_and_pending()
        if not hasattr(importlib.import_module(module), name)
    ]
    assert unresolved == []


def test_every_pending_import_names_the_issue_that_ends_it() -> None:
    surface = _surface()
    without = [
        m for m, (_n, why) in surface.PENDING.items() if not re.search(r"#\d+", why)
    ]
    assert without == []


def _declared_objects() -> set[int]:
    """The ids of every declared object and of ``metaseed.__all__``."""
    objects = {id(getattr(metaseed, n)) for n in metaseed.__all__}
    for module, names in _surface().DECLARED.items():
        loaded = importlib.import_module(module)
        objects.update(id(getattr(loaded, n)) for n in names)
    return objects


def _ports() -> list[tuple[str, type]]:
    """``(dotted name, class)`` per declared ``Protocol``."""
    found = []
    for module, names in _surface().DECLARED.items():
        loaded = importlib.import_module(module)
        for name in names:
            value = getattr(loaded, name)
            if isinstance(value, type) and getattr(value, "_is_protocol", False):
                found.append((f"{module}.{name}", value))
    return found


def _resolve(module: str, name: str) -> object | None:
    """What ``name`` means in ``module``, an import under ``TYPE_CHECKING`` included."""
    loaded = importlib.import_module(module)
    if hasattr(loaded, name):
        return getattr(loaded, name)
    for node in ast.walk(ast.parse(inspect.getsource(loaded))):
        if not isinstance(node, ast.ImportFrom):
            continue
        for alias in node.names:
            if (alias.asname or alias.name) == name:
                source = importlib.util.resolve_name(
                    "." * node.level + (node.module or ""), loaded.__package__
                )
                return getattr(importlib.import_module(source), alias.name, None)
    return None


def _returned_metaseed_types(port: type) -> list[tuple[str, type]]:
    """``(method, type)`` per metaseed class a method of ``port`` returns."""
    found = []
    for method, value in vars(port).items():
        if method.startswith("_") or not callable(value):
            continue
        returned = inspect.signature(value).return_annotation
        if not isinstance(returned, str):
            continue
        for node in ast.walk(ast.parse(returned, mode="eval")):
            if isinstance(node, ast.Name):
                named = _resolve(port.__module__, node.id)
                if isinstance(named, type) and named.__module__.startswith("metaseed"):
                    found.append((method, named))
    return found


def test_a_declared_port_returns_only_declared_types() -> None:
    """A host that implements a port builds what its methods return (hub #395)."""
    declared = _declared_objects()
    undeclared = [
        f"{port}.{method}: {returned.__module__}.{returned.__name__}"
        for port, cls in _ports()
        for method, returned in _returned_metaseed_types(cls)
        if id(returned) not in declared
    ]
    assert undeclared == []


def _rows(heading: str) -> dict[str, tuple[str, ...]]:
    text = _CONTRACT.read_text(encoding="utf-8")
    section = text.split("## Integration surface", 1)[1].split("\n## ", 1)[0]
    table = section.split(heading, 1)[1].split("\n\n", 1)[0]
    rows = {}
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells[0].startswith("`"):
            continue  # the header's rest and the separator row
        rows[cells[0].strip("`")] = tuple(re.findall(r"`([^`]+)`", cells[1]))
    return rows


def test_the_contract_page_lists_the_declared_surface() -> None:
    assert _rows("| Module | Names |\n") == _surface().DECLARED


def test_the_contract_page_lists_the_pending_imports() -> None:
    pending = {m: names for m, (names, _why) in _surface().PENDING.items()}
    assert _rows("| Module | Names | Why") == pending


_HOST_INTERFACES = {"metaseed.cli.plugin_host"}
_APPLICATIONS = ("metaseed.cli", "metaseed.ui", "metaseed.agent")


def _runtime_modules(path: Path) -> set[str]:
    """Modules ``path`` imports at run time; ``if TYPE_CHECKING:`` blocks skipped."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    typing_only = {
        id(node)
        for block in ast.walk(tree)
        if isinstance(block, ast.If) and "TYPE_CHECKING" in ast.unparse(block.test)
        for node in ast.walk(block)
    }
    modules: set[str] = set()
    for node in ast.walk(tree):
        if id(node) in typing_only:
            continue
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules |= {alias.name for alias in node.names}
    return modules


def test_a_plugin_reaches_an_application_only_through_its_host_interface() -> None:
    """A plugin's commands use ``metaseed.cli.plugin_host``; its pages get the
    session from ``get_state`` and import nothing of ``metaseed.ui`` at run time (#794).
    """
    reaching = sorted(
        f"{path.relative_to(_ROOT)}: {module}"
        for path in (_ROOT / "packages").glob("*/src/**/*.py")
        for module in _runtime_modules(path)
        if module.startswith(_APPLICATIONS) and module not in _HOST_INTERFACES
    )
    assert reaching == []


def test_every_pending_import_is_still_made() -> None:
    """A pending entry whose consumer moved on is removed, with what it kept alive.

    The re-exports kept at old paths exist only for the imports listed here; once
    ``tests/hub_contract.py`` is regenerated without one, this fails until the
    entry and its re-export go.
    """
    made: dict[str, set[str | None]] = {}
    for _where, module, name in _plugin_imports():
        made.setdefault(module, set()).add(name)
    for module, names in HUB_IMPORTS.items():
        made.setdefault(module, set()).update(names or [None])
    stale = [
        f"{module}.{name}" if name else module
        for module, (names, _why) in _surface().PENDING.items()
        for name in (names or (None,))
        if name not in made.get(module, set())
    ]
    assert stale == []
