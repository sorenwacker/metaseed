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
#: seek was held back from 2026-12-12 until its live suite was reliable (#645).
HELD_BACK: dict[str, int] = {}

SEEK_INSTANCE = ROOT / "packages" / "metaseed-seek" / "tests" / "seek_instance"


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


def test_the_seek_leg_starts_a_seek_before_testing() -> None:
    """SEEK is no public service: the leg tests against one it starts itself."""
    steps = _steps()
    publish = next(
        n for n, step in enumerate(steps) if "pypi-publish" in step.get("uses", "")
    )
    started = [
        n
        for n, step in enumerate(steps)
        if "seek_instance/run.sh" in step.get("run", "")
    ]
    script = (SEEK_INSTANCE / "run.sh").read_text()

    assert started and started[0] < publish, "the seek leg runs no SEEK instance"
    assert "pytest packages/metaseed-seek/tests" in script
    assert '"not selenium"' in script and "not network" not in script
    assert '"$@"' in script, "the leg's --junitxml must reach pytest"


def test_the_live_seek_keeps_no_password_in_a_file() -> None:
    """The passwords are generated per run; a file holds only references."""
    compose = yaml.safe_load((SEEK_INSTANCE / "compose.yaml").read_text())
    passwords = [
        value
        for service in compose["services"].values()
        for key, value in (service.get("environment") or {}).items()
        if "PASSWORD" in key
    ] + [compose["x-seek"]["environment"]["POSTGRES_PASSWORD"]]
    script = (SEEK_INSTANCE / "run.sh").read_text()

    assert passwords and all(str(v).startswith("${") for v in passwords), passwords
    assert "openssl rand" in script
    assert (
        "ENV.fetch('SEEK_ADMIN_PASSWORD')"
        in (SEEK_INSTANCE / "bootstrap.rb").read_text()
    )


def test_make_seek_live_runs_the_release_s_instance() -> None:
    makefile = (ROOT / "Makefile").read_text()

    assert "\nseek-live:" in makefile
    target = makefile.split("\nseek-live:", 1)[1].split("\n\n", 1)[0]
    assert "seek_instance/run.sh" in target


def test_a_change_to_the_seek_instance_is_proven_before_a_release() -> None:
    workflow = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "seek-live.yml").read_text()
    )
    # PyYAML reads the bare key `on` as True.
    triggers = workflow.get("on", workflow.get(True))
    runs = [
        step.get("run", "")
        for job in workflow["jobs"].values()
        for step in job["steps"]
    ]

    assert "workflow_dispatch" in triggers
    assert (
        "packages/metaseed-seek/tests/seek_instance/**"
        in (triggers["pull_request"]["paths"])
    )
    assert any("seek_instance/run.sh" in run for run in runs)


def _install(steps: list[dict]) -> str:
    return next(step["run"] for step in steps if "uv sync" in step.get("run", ""))


def test_the_plugin_tests_get_the_extras_they_import() -> None:
    """SEEK's tests import the UI and rdflib; a leg without them stops at collection.

    Found by the first run on GitHub's runners (2026-12-13): a local
    environment holds every extra and hid it.
    """
    live = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "seek-live.yml").read_text()
    )
    live_install = _install(next(iter(live["jobs"].values()))["steps"])
    leg_install = _install(_steps())

    for install in (leg_install, live_install):
        assert "--extra ui" in install and "--extra dcat" in install, install
