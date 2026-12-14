"""A test that passes without executing one of its asserts fails.

A test whose asserts sit in a loop over a collection that turns out empty, or
behind a branch the run does not take, passes whatever the code does. The
static gate in ``tests/test_every_test_can_fail.py`` cannot see that: the
assert is there, it just never runs. This plugin counts the asserts each test
passes (pytest's ``pytest_assertion_pass`` hook, enabled by
``enable_assertion_pass_hook`` in pyproject) and fails a passing test that
contains an ``assert`` statement yet executed none.

A test that checks only through ``pytest.raises``, ``pytest.fail`` or a mock's
``assert_*`` call has no ``assert`` statement and is not judged here.
"""

from __future__ import annotations

import ast
import functools
import inspect
import textwrap
from collections.abc import Callable, Generator
from typing import Any

import pytest

_PASSED = pytest.StashKey[int]()

_STALE_BYTECODE_HINT = (
    "If every test fails this way, the rewritten assertions were cached before "
    "enable_assertion_pass_hook was set: delete the __pycache__ folders under "
    "tests/ and packages/*/tests/ and run again."
)


def pytest_assertion_pass(item: pytest.Item, lineno: int, orig: str, expl: str) -> None:
    """Count an assert that held, against the test that ran it."""
    item.stash[_PASSED] = item.stash.get(_PASSED, 0) + 1


@functools.cache
def _has_assert(func: Callable[..., Any]) -> bool:
    """Whether the test function's own source holds an ``assert`` statement."""
    try:
        source = textwrap.dedent(inspect.getsource(func))
    except (OSError, TypeError):
        return False
    return any(isinstance(node, ast.Assert) for node in ast.walk(ast.parse(source)))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item, call: pytest.CallInfo[None]
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Fail a passing test that executed none of the asserts it contains."""
    report = yield
    if call.when != "call" or not report.passed or item.stash.get(_PASSED, 0):
        return report
    function = getattr(item, "function", None)
    if function is None or not _has_assert(function):
        return report
    report.outcome = "failed"
    report.longrepr = (
        f"{item.nodeid} passed without executing any of its asserts, so it "
        "would pass whatever the code does: a loop over nothing, or a branch "
        "this run did not take. " + _STALE_BYTECODE_HINT
    )
    return report
