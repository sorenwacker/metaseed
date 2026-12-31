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

import pytest
import yaml

from metaseed import adapters

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / ".github" / "workflows" / "release.yml"

#: Plugins out of the publish matrix, each with the issue naming its return.
#: seek was held back from 2026-12-12 until its live suite was reliable (#645).
HELD_BACK: dict[str, int] = {}

SEEK_INSTANCE = ROOT / "packages" / "metaseed-seek" / "tests" / "seek_instance"
BRAPI_INSTANCE = ROOT / "packages" / "metaseed-brapi" / "tests" / "brapi_instance"

#: Plugins whose leg starts a throwaway instance of the service: SEEK is no
#: public service, and BrAPI's public test server held 0.91.1 back when its
#: certificate expired (2026-12-25).
INSTANCES = {"seek": SEEK_INSTANCE, "brapi": BRAPI_INSTANCE}
LIVE = ROOT / ".github" / "workflows" / "plugin-live.yml"


def _needs(job: dict) -> set[str]:
    needs = job.get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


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


@pytest.mark.parametrize("plugin", sorted(INSTANCES))
def test_the_leg_starts_the_instance_before_testing(plugin: str) -> None:
    """The leg of a plugin with an instance tests against the one it starts."""
    steps = _steps()
    publish = next(
        n for n, step in enumerate(steps) if "pypi-publish" in step.get("uses", "")
    )
    started = [
        n
        for n, step in enumerate(steps)
        if "${{ matrix.adapter }}_instance/run.sh" in step.get("run", "")
    ]
    script = (INSTANCES[plugin] / "run.sh").read_text()

    assert started and started[0] < publish, "no leg runs its plugin's instance"
    assert f"pytest packages/metaseed-{plugin}/tests" in script
    assert '"not selenium"' in script and "not network" not in script
    assert '"$@"' in script, "the leg's --junitxml must reach pytest"
    # The script runs other tests when SEEK_LIVE_TESTS names them; no workflow
    # may, or a plugin would be published on another suite than its own.
    workflows = [p.read_text() for p in (ROOT / ".github" / "workflows").glob("*.yml")]
    assert not any("_LIVE_TESTS" in text for text in workflows)


def _passwords(compose: dict) -> list[str]:
    blocks = [s.get("environment") or {} for s in compose["services"].values()]
    blocks += [
        v.get("environment") or {}
        for k, v in compose.items()
        if k.startswith("x-") and isinstance(v, dict)
    ]
    return [str(v) for env in blocks for k, v in env.items() if "PASSWORD" in k]


@pytest.mark.parametrize("plugin", sorted(INSTANCES))
def test_the_live_instance_keeps_no_password_in_a_file(plugin: str) -> None:
    """The passwords are generated per run; a file holds only references."""
    instance = INSTANCES[plugin]
    passwords = _passwords(yaml.safe_load((instance / "compose.yaml").read_text()))
    keys = [
        line.split("=", 1)[0].strip().lower()
        for path in instance.glob("*.properties")
        for line in path.read_text().splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    ]

    assert passwords and all(v.startswith("${") for v in passwords), passwords
    assert "openssl rand" in (instance / "run.sh").read_text()
    assert not [k for k in keys if "password" in k], "a password in a file"


def test_the_live_brapi_image_is_pinned_by_digest() -> None:
    """The image's ``v2`` tag moves; a digest is the server the release proved."""
    compose = yaml.safe_load((BRAPI_INSTANCE / "compose.yaml").read_text())

    assert "@sha256:" in compose["services"]["brapi"]["image"]


def test_the_brapi_live_tests_follow_brapi_url() -> None:
    """Every live BrAPI test reaches the server run.sh started, not the public one."""
    tests = ROOT / "packages" / "metaseed-brapi" / "tests" / "test_brapi"
    live = [p for p in tests.glob("test_*.py") if "mark.network" in p.read_text()]
    script = (BRAPI_INSTANCE / "run.sh").read_text()

    assert 'os.environ.get("BRAPI_URL"' in (tests / "live.py").read_text()
    assert live
    for path in live:
        assert "from .live import LIVE_URL" in path.read_text(), path.name
    assert "BRAPI_URL=" in script


@pytest.mark.parametrize("plugin", sorted(INSTANCES))
def test_make_runs_the_release_s_instance(plugin: str) -> None:
    makefile = (ROOT / "Makefile").read_text()

    assert f"\n{plugin}-live:" in makefile
    target = makefile.split(f"\n{plugin}-live:", 1)[1].split("\n\n", 1)[0]
    assert f"{plugin}_instance/run.sh" in target


def test_a_change_to_an_instance_is_proven_before_a_release() -> None:
    workflow = yaml.safe_load(LIVE.read_text())
    # PyYAML reads the bare key `on` as True.
    triggers = workflow.get("on", workflow.get(True))
    (job,) = workflow["jobs"].values()
    runs = [step.get("run", "") for step in job["steps"]]

    assert "workflow_dispatch" in triggers
    assert sorted(job["strategy"]["matrix"]["adapter"]) == sorted(INSTANCES)
    for plugin in INSTANCES:
        assert (
            f"packages/metaseed-{plugin}/tests/{plugin}_instance/**"
            in triggers["pull_request"]["paths"]
        )
    assert any("${{ matrix.adapter }}_instance/run.sh" in run for run in runs)


def _install(steps: list[dict]) -> str:
    return next(step["run"] for step in steps if "uv sync" in step.get("run", ""))


def test_the_plugin_tests_get_the_extras_they_import() -> None:
    """SEEK's tests import the UI and rdflib; a leg without them stops at collection.

    Found by the first run on GitHub's runners (2026-12-13): a local
    environment holds every extra and hid it.
    """
    live = yaml.safe_load(LIVE.read_text())
    live_install = _install(next(iter(live["jobs"].values()))["steps"])
    leg_install = _install(_steps())

    for install in (leg_install, live_install):
        assert "--extra ui" in install and "--extra dcat" in install, install


def _step(steps: list[dict], needle: str) -> dict | None:
    return next((s for s in steps if needle in s.get("run", "")), None)


def test_a_held_back_leg_proves_the_last_published_plugin_on_this_release() -> None:
    """``metaseed[all]`` pairs the new core with a held-back plugin's last version (#888).

    The leg of a plugin it holds back installs this release's wheels with that
    version from PyPI in place of the plugin's own wheel and runs that version's tests, from its tag, without the
    live and browser tests.
    """
    steps = _steps()
    tested = next(
        s
        for s in steps
        if "packages/metaseed-${{ matrix.adapter }}/tests" in s.get("run", "")
    )
    pairing = _step(steps, "git worktree add")

    assert tested.get("continue-on-error") is True, (
        "a failed plugin must reach the pairing"
    )
    assert pairing is not None, "no step tests the last published plugin"
    assert "steps." + tested["id"] + ".outcome" in pairing["if"]
    run = pairing["run"]
    assert "pypi.org/pypi/metaseed-${{ matrix.adapter }}/json" in run
    assert "dist/" in run and "install" in run
    assert '-m "not network and not selenium"' in run
    publish = next(s for s in steps if "pypi-publish" in s.get("uses", ""))
    assert "steps." + tested["id"] + ".outcome == 'success'" in publish["if"]


def test_the_pairing_installs_the_other_plugins_of_this_release() -> None:
    """The pair is what ``metaseed[all]`` installs: every other plugin at this release.

    The leg installed the core and metaseed-profiles alone, so the last
    metaseed-seek's tests, which read the ena and pride profiles, failed on
    any core: v0.94.0's seek leg held metaseed back that way.
    """
    run = _step(_steps(), "git worktree add")["run"]

    assert "find dist -name 'metaseed_*.whl'" in run, (
        "the other plugins' wheels are not installed"
    )
    assert '! -name "metaseed_${{ matrix.adapter }}-*"' in run, (
        "the held-back plugin's own wheel must not replace its last version"
    )
    assert "$others" in run.split("uv pip install", 1)[1]


def test_a_rerun_leg_records_its_new_outcome() -> None:
    """A leg run again replaces the outcome its first attempt recorded.

    upload-artifact v4 refuses a name already uploaded in the run, so a seek
    leg rerun after v0.94.0's failure would have published the plugin and then
    left *failed* for the core to read, holding metaseed back for good.
    """
    upload = next(
        s
        for s in _steps()
        if "upload-artifact" in s.get("uses", "")
        and "adapter-state" in str(s.get("with", {}).get("name", ""))
    )

    assert upload["with"].get("overwrite") is True


def test_metaseed_waits_for_every_plugin_or_its_proven_pairing() -> None:
    """A held-back plugin whose last version fails on this release holds metaseed back."""
    jobs = yaml.safe_load(RELEASE.read_text())["jobs"]
    publish = jobs["publish"]
    record = _step(_steps(), "adapter-state")

    assert "publish-adapter" in _needs(publish)
    assert "always()" in publish["if"], "a held-back plugin must not skip the core"
    assert "needs.hub-suite.result == 'success'" in publish["if"]
    assert record is not None and record.get("if") == "always()"
    states = _step(publish["steps"], "adapter-state")
    assert states is not None, "the core does not read the legs' outcomes"
    assert "proven" in states["run"] and "exit 1" in states["run"]
    listed = states["run"].split("for adapter in ", 1)[1].split(";", 1)[0].split()
    assert sorted(listed) == sorted(_published()), "the core reads other legs"


def test_plugin_tests_reach_examples_and_specs_through_the_installed_plugin() -> None:
    """The pairing runs a plugin's tests against the installed plugin.

    metaseed finds a plugin's examples and specs where the plugin is installed
    (``example_files()``, the spec loader); in the pairing that is the version
    from PyPI, not ``packages/`` of the checkout. A test that compared them
    with a path into ``packages/`` found none: v0.95.0's pairing of
    metaseed-seek 0.94.1 failed on it and held metaseed back.
    """
    import re

    into_packages = re.compile(
        r"packages/metaseed-[\w-]+/src/metaseed/\w+/(examples|specs)\b"
    )
    offenders = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in sorted((ROOT / "packages").glob("*/tests/**/*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if into_packages.search(line)
    ]

    assert offenders == [], "use Path(metaseed.<plugin>.__file__).parent: " + ", ".join(
        offenders
    )
