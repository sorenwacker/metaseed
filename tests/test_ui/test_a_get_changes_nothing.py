"""A GET route of the web interface only reads (#656).

``LocalRequestGuard`` refuses a cross-site request only when it changes
something (POST, PUT, PATCH, DELETE): a browser sends a GET from any page
without asking, an image tag is enough. A GET handler that resets the session
or saves a dataset is therefore reachable by every website the user opens;
*Load Example* on GET overwrote a saved dataset that way. This gate reads
every route handler registered with ``.get(`` and fails when it calls one of
the state-changing functions below.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_SOURCES = sorted(
    [
        *(ROOT / "src" / "metaseed" / "ui").rglob("*.py"),
        *(ROOT / "packages").glob("*/src/metaseed/*/ui/**/*.py"),
    ]
)
# Calls that change what the user has: the session, a draft, a saved dataset.
STATE_CHANGES = frozenset({"reset", "save_dataset", "delete_dataset"})
# Session fields whose assignment changes what is open.
STATE_FIELDS = frozenset({"dataset_name"})


def _is_get_route(decorator: ast.expr) -> bool:
    return (
        isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr == "get"
        and bool(decorator.args)
        and isinstance(decorator.args[0], ast.Constant)
        and isinstance(decorator.args[0].value, str)
        and decorator.args[0].value.startswith("/")
    )


def _called_name(call: ast.Call) -> str | None:
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    if isinstance(call.func, ast.Name):
        return call.func.id
    return None


def _assigned_field(node: ast.AST) -> str | None:
    targets = (
        node.targets
        if isinstance(node, ast.Assign)
        else [node.target]
        if isinstance(node, (ast.AugAssign, ast.AnnAssign))
        else []
    )
    for target in targets:
        if isinstance(target, ast.Attribute) and target.attr in STATE_FIELDS:
            return f"{target.attr} ="
    return None


def _state_changing_get_routes() -> list[str]:
    found = []
    for path in UI_SOURCES:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            routes = [d for d in node.decorator_list if _is_get_route(d)]
            if not routes:
                continue
            calls = {
                name
                for inner in ast.walk(node)
                if isinstance(inner, ast.Call)
                and (name := _called_name(inner)) in STATE_CHANGES
            } | {name for inner in ast.walk(node) if (name := _assigned_field(inner))}
            if calls:
                route = routes[0].args[0].value  # type: ignore[attr-defined]
                found.append(
                    f"{path.relative_to(ROOT)}: GET {route} calls {sorted(calls)}"
                )
    return found


def test_the_scan_reads_the_interface_sources() -> None:
    assert len(UI_SOURCES) > 20


def test_no_get_route_changes_state() -> None:
    assert _state_changing_get_routes() == []


def test_the_gate_catches_a_get_that_resets() -> None:
    source = "@app.get('/wipe')\nasync def wipe():\n    state.reset()\n"
    tree = ast.parse(source)
    handler = tree.body[0]
    assert isinstance(handler, ast.AsyncFunctionDef)
    assert _is_get_route(handler.decorator_list[0])
    assert any(
        isinstance(n, ast.Call) and _called_name(n) == "reset"
        for n in ast.walk(handler)
    )


def test_the_gate_catches_a_get_that_opens_a_dataset() -> None:
    source = "@app.get('/open')\nasync def open_():\n    state.dataset_name = 'x'\n"
    handler = ast.parse(source).body[0]
    assert any(_assigned_field(n) == "dataset_name =" for n in ast.walk(handler))
