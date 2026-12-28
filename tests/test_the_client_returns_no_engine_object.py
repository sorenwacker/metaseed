"""No public member of ``MetaseedClient`` hands out an engine object (ADR 008, #484).

A host that holds an ``EntityNode``, a store or a helper of ``metaseed.engine``
can change records past validation and couples itself to the engine. The
client returns its own ``Entity`` and ``EntityNode`` (``metaseed.api``), schemas
and plain data; this reads the return annotation of every public method and
property and fails on a type defined in ``metaseed.engine`` that ``metaseed.api``
does not export. The engine's frozen value types a host needs, such as
``LinkReport``, are exported there, so naming one never imports the engine.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import sys
import typing
from typing import Any

import metaseed.api
from metaseed.api import MetaseedClient

#: The types ``metaseed.api`` exports, which a host may name.
_EXPORTED = {getattr(metaseed.api, name) for name in metaseed.api.__all__}


def _types_in(hint: Any) -> list[type]:
    """Every class named in a type hint, inside unions and generics too."""
    if isinstance(hint, type):
        return [hint, *(t for arg in typing.get_args(hint) for t in _types_in(arg))]
    return [t for arg in typing.get_args(hint) for t in _types_in(arg)]


def _checking_names(module_name: str) -> dict[str, Any]:
    """The names a module imports under ``TYPE_CHECKING``, which its annotations use."""
    module = sys.modules[module_name]
    names: dict[str, Any] = {}
    for node in ast.walk(ast.parse(inspect.getsource(module))):
        if not (
            isinstance(node, ast.If)
            and getattr(node.test, "id", None) == "TYPE_CHECKING"
        ):
            continue
        for statement in node.body:
            if isinstance(statement, ast.ImportFrom):
                source = importlib.import_module(
                    "." * statement.level + (statement.module or ""), module.__package__
                )
                for alias in statement.names:
                    names[alias.asname or alias.name] = getattr(source, alias.name)
    return names


def _engine_returns(cls: type) -> list[str]:
    """``member: type`` for each public member of ``cls`` whose result is an engine type."""
    found = []
    for name, member in inspect.getmembers(cls):
        if name.startswith("_"):
            continue
        function = member.fget if isinstance(member, property) else member
        if not callable(function):
            continue
        module = function.__module__
        hints = typing.get_type_hints(
            function, globalns={**vars(sys.modules[module]), **_checking_names(module)}
        )
        returned = hints.get("return")
        found.extend(
            f"{name}: {t.__module__}.{t.__qualname__}"
            for t in _types_in(returned)
            if t.__module__.startswith("metaseed.engine") and t not in _EXPORTED
        )
    return found


def test_no_public_client_member_returns_an_engine_type() -> None:
    assert _engine_returns(MetaseedClient) == []
