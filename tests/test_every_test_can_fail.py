"""Every test must be able to fail.

A test that is always skipped, has an empty body, or checks nothing passes on
broken code, which is worse than no test: it reports cover that is not there.
"""

from __future__ import annotations

import ast
from pathlib import Path

TESTS = Path(__file__).parent
ROOT = TESTS.parent

#: Calls that check without an ``assert`` statement.
_CHECKING_CALLS = frozenset({"raises", "warns", "fail", "deprecated_call"})

#: Tests whose check lives in a helper they call; each names that helper.
_CHECKED_BY_A_HELPER = {
    "test_cli/test_extract_input_errors.py::test_run_reports_an_unusable_mapping_file": "_input_error",
    "test_cli/test_extract_input_errors.py::test_run_reports_a_missing_mapping_file": "_input_error",
    "test_cli/test_extract_input_errors.py::test_records_that_are_not_json_are_reported": "_input_error",
    "test_isatab/test_every_term_source_is_declared.py::test_a_characteristic_embedded_in_its_sample_has_its_source_declared": "_check",
    "test_validators/test_uri_field_pattern_constraint.py::test_every_documented_constraint_accepts_a_satisfying_value": "model",
    "packages/metaseed-ena/tests/test_ena/test_export.py::test_ena_export_validates_against_official_sra_xsd": "validate",
    "test_ui/test_an_error_stays_until_closed_selenium.py::test_an_explorer_error_stays_until_closed": "_error_stays_until_closed",
    "test_ui/test_an_error_stays_until_closed_selenium.py::test_a_refused_save_in_the_builder_stays_until_closed": "_error_stays_until_closed",
    "test_ui/test_the_explorer_names_and_filters_profiles_selenium.py::test_a_field_one_version_lacks_names_that_version": "_reads",
}


def _tests() -> list[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    found = []
    # The suite's own tests and each plugin distribution's (ADR 007).
    paths = [*TESTS.rglob("test_*.py"), *ROOT.glob("packages/*/tests/**/test_*.py")]
    for path in sorted(paths):
        rel = (
            path.relative_to(TESTS).as_posix()
            if path.is_relative_to(TESTS)
            else path.relative_to(ROOT).as_posix()
        )
        found.extend(
            (rel, node)
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        )
    return found


def _is_unconditional_skip(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    return ast.unparse(target) == "pytest.mark.skip"


def _checks(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for inner in ast.walk(node):
        if isinstance(inner, (ast.Assert, ast.Raise)):
            return True
        if isinstance(inner, ast.Call):
            func = inner.func
            name = (
                func.attr
                if isinstance(func, ast.Attribute)
                else getattr(func, "id", "")
            )
            # A mock's assert_called_with, assert_not_awaited, ...
            if name in _CHECKING_CALLS or name.startswith("assert_"):
                return True
    return False


def test_no_test_is_skipped_unconditionally() -> None:
    skipped = [
        f"{rel}::{node.name}"
        for rel, node in _tests()
        if any(_is_unconditional_skip(d) for d in node.decorator_list)
    ]
    assert not skipped, "delete or fix these instead of skipping them:\n" + "\n".join(
        skipped
    )


def test_every_test_checks_something() -> None:
    unchecked = [
        f"{rel}::{node.name}"
        for rel, node in _tests()
        if not isinstance(node, ast.ClassDef)
        and node.name.startswith("test")
        and f"{rel}::{node.name}" not in _CHECKED_BY_A_HELPER
        and not _checks(node)
    ]
    assert not unchecked, "these tests pass whatever the code does:\n" + "\n".join(
        unchecked
    )


def test_every_allowlisted_test_still_calls_its_helper() -> None:
    by_key = {
        f"{rel}::{n.name}": n for rel, n in _tests() if not isinstance(n, ast.ClassDef)
    }
    stale = []
    for key, helper in _CHECKED_BY_A_HELPER.items():
        node = by_key.get(key)
        if node is None or helper not in ast.unparse(node):
            stale.append(key)
    assert not stale, "remove these from the allowlist:\n" + "\n".join(stale)


#: Test files that may call ``pytest.skip``, each because the environment cannot
#: run them. A skip for any other reason turns a failure into a pass
#: (docs/development/testing.md, "A test fails when the code is wrong").
_SKIPS_FOR_THE_ENVIRONMENT = {
    "test_specs/test_merge/test_rule_differences_shown.py": "node is not installed",
    "test_ui/test_explorer_png_export.py": "node is not installed",
    "test_ui/test_a_lookup_shows_the_latest_answer.py": "node is not installed",
    "live_seek.py": "no live SEEK configured",
    "live_ols.py": "the Ontology Lookup Service did not answer",
    "test_ui/test_pull_from_a_repository_tutorial_selenium.py": "ENA, MetaboLights or OLS did not answer",
    "packages/metaseed-seek/tests/test_seek/test_live_model_ttl.py": "no live SEEK configured",
    "packages/metaseed-seek/tests/test_seek/test_import_selenium.py": "no live SEEK configured",
    "packages/metaseed-seek/tests/test_seek/test_live_connection.py": "no live SEEK configured",
}


def _test_files() -> list[tuple[str, ast.Module]]:
    paths = [*TESTS.rglob("test_*.py"), *ROOT.glob("packages/*/tests/**/test_*.py")]
    return [
        (
            path.relative_to(TESTS).as_posix()
            if path.is_relative_to(TESTS)
            else path.relative_to(ROOT).as_posix(),
            ast.parse(path.read_text()),
        )
        for path in sorted(paths)
    ]


def _python_files() -> list[tuple[str, ast.Module]]:
    """Every Python file of the tests, the helpers they import included.

    A skip in a helper skips every test that calls it, so a helper is held to
    the rule a test file is.
    """
    paths = [*TESTS.rglob("*.py"), *ROOT.glob("packages/*/tests/**/*.py")]
    return [
        (
            path.relative_to(TESTS).as_posix()
            if path.is_relative_to(TESTS)
            else path.relative_to(ROOT).as_posix(),
            ast.parse(path.read_text()),
        )
        for path in sorted(paths)
    ]


def test_a_skip_is_only_for_an_environment_that_cannot_run_the_test() -> None:
    skipping = sorted(
        {
            rel
            for rel, tree in _python_files()
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "pytest.skip"
        }
    )

    unlisted = [rel for rel in skipping if rel not in _SKIPS_FOR_THE_ENVIRONMENT]
    stale = [rel for rel in _SKIPS_FOR_THE_ENVIRONMENT if rel not in skipping]
    assert not unlisted, (
        "these skip for a reason other than the environment; fail instead, or "
        "parametrise over only the cases that have something to check:\n"
        + "\n".join(unlisted)
    )
    assert not stale, "remove these from _SKIPS_FOR_THE_ENVIRONMENT:\n" + "\n".join(
        stale
    )


def _offers_an_error(value: ast.expr) -> bool:
    """``"error" in data`` and the like, as one side of an ``or``."""
    return any(
        isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Constant)
        and node.left.value == "error"
        and any(isinstance(op, ast.In) for op in node.ops)
        for node in ast.walk(value)
    )


def test_no_assertion_accepts_an_error_as_a_pass() -> None:
    accepting = [
        f"{rel}:{node.lineno}: {ast.unparse(node.test)}"
        for rel, tree in _test_files()
        for node in ast.walk(tree)
        if isinstance(node, ast.Assert)
        and isinstance(node.test, ast.BoolOp)
        and isinstance(node.test.op, ast.Or)
        and any(_offers_an_error(value) for value in node.test.values)
    ]

    assert not accepting, (
        "these pass when the code answers with an error:\n" + "\n".join(accepting)
    )
