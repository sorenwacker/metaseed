"""A release publishes a plugin only when that plugin is proven (#644).

Owner decision, 2026-12-12: nothing in an alpha or beta state is published.
Every tag published all five adapter plugins, though none of their live suites
-- the tests against the real service -- ran before publishing. The rule and
what counts as proven are in docs/development/contributing.md, "Which plugins
a release publishes"; these tests are its mechanism.
"""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

from metaseed import adapters

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / ".github" / "workflows" / "release.yml"

#: Plugins out of the publish matrix, each with the issue naming its return.
HELD_BACK = {"seek": 645}


def _publish_job() -> dict:
    return yaml.safe_load(RELEASE.read_text())["jobs"]["publish-adapter"]


def _published() -> list[str]:
    return list(_publish_job()["strategy"]["matrix"]["adapter"])


def _steps() -> list[dict]:
    return _publish_job()["steps"]


def test_each_leg_tests_its_plugin_before_publishing() -> None:
    steps = _steps()
    names = [step.get("name", "") for step in steps]
    publish = next(
        n for n, step in enumerate(steps) if "pypi-publish" in step.get("uses", "")
    )
    tested = [
        n
        for n, step in enumerate(steps)
        if "pytest" in step.get("run", "")
        and "packages/metaseed-${{ matrix.adapter }}/tests" in step.get("run", "")
    ]

    assert tested, f"no step runs the plugin's tests: {names}"
    assert tested[0] < publish, "the plugin's tests must run before it is published"
    run = steps[tested[0]]["run"]
    assert "not network" not in run, "the live suite must run, not be deselected"
    assert "selenium" in run, "browser tests need a server the release does not start"


def test_a_skipped_test_holds_the_plugin_back() -> None:
    """A live test that skipped proved nothing about the service."""
    steps = _steps()
    publish = next(
        n for n, step in enumerate(steps) if "pypi-publish" in step.get("uses", "")
    )
    checks = [
        n
        for n, step in enumerate(steps)
        if "skipped" in step.get("run", "") and "exit 1" in step.get("run", "")
    ]

    assert checks and checks[0] < publish, "no step fails the leg on a skipped test"


def test_a_held_back_plugin_is_not_published() -> None:
    assert not set(HELD_BACK) & set(_published()), _published()


def test_every_adapter_plugin_is_published_or_held_back() -> None:
    plugins = {
        p.name.removeprefix("metaseed-") for p in ROOT.glob("packages/metaseed-*")
    }
    adapter_plugins = plugins - {"profiles"}

    assert set(_published()) | set(HELD_BACK) == adapter_plugins


def _live_calls(plugin: str) -> set[str]:
    """Names called inside the plugin's tests marked ``network``."""
    called: set[str] = set()
    for path in (ROOT / "packages" / f"metaseed-{plugin}" / "tests").rglob("test_*.py"):
        tree = ast.parse(path.read_text())
        module_live = "pytestmark = pytest.mark.network" in path.read_text()
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith(
                "test"
            ):
                continue
            marks = [ast.unparse(d) for d in node.decorator_list]
            if not module_live and not any("mark.network" in m for m in marks):
                continue
            for inner in ast.walk(node):
                if isinstance(inner, ast.Name):
                    called.add(inner.id)
                elif isinstance(inner, ast.Attribute):
                    called.add(inner.attr)
    return called


def test_every_action_of_a_published_plugin_has_a_live_test() -> None:
    """Each declared action runs against the real service in some live test."""
    missing = []
    for adapter in adapters.all_adapters():
        if adapter.extra not in _published():
            continue
        calls = _live_calls(adapter.extra)
        for action in adapter.actions:
            function = action.ref.rsplit(":", 1)[-1]
            if function not in calls:
                missing.append(f"{adapter.extra}: {action.label} ({action.ref})")

    assert not missing, "actions no live test runs: " + "; ".join(missing)
