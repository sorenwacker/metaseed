"""A live test of a term check skips when the Ontology Lookup Service did not answer.

During an outage such a check reports *not checked*, and a live test that
compared its findings failed as if the plugin were broken (``tests/live_ols.py``).
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The checks that look terms up in the Ontology Lookup Service.
_TERM_CHECKS = {"validate_cv", "validate_cv_terms"}


def _is_network(decorator: ast.expr) -> bool:
    return ast.unparse(decorator) == "pytest.mark.network"


def _calls(function: ast.FunctionDef) -> set[str]:
    return {
        ast.unparse(node.func).rsplit(".", 1)[-1]
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
    }


def test_a_live_term_check_passes_its_findings_through_answered() -> None:
    paths = [
        *ROOT.glob("tests/**/test_*.py"),
        *ROOT.glob("packages/*/tests/**/test_*.py"),
    ]
    unguarded = [
        f"{path.relative_to(ROOT).as_posix()}::{node.name}"
        for path in sorted(paths)
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.FunctionDef)
        and any(_is_network(d) for d in node.decorator_list)
        and _calls(node) & _TERM_CHECKS
        and "answered" not in _calls(node)
    ]

    assert not unguarded, (
        "these live tests fail when OLS does not answer; pass the findings "
        "through tests.live_ols.answered:\n" + "\n".join(unguarded)
    )
