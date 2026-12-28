"""A release runs metaseed-hub's suite against itself and checks the contract (#699).

``tests/hub_contract.py`` resolves the names the hub imports, but a name that
resolves can be called the wrong way: when ``check_entity_terms`` made its
``source`` argument required, the contract passed and the hub's entity form
raised a ``TypeError``. Nothing regenerated the contract either, and it fell
more than 30 names behind. The rule is in docs/specification/api-contract.md;
these tests are its mechanism.
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def _jobs() -> dict:
    return yaml.safe_load(RELEASE.read_text())["jobs"]


def _runs(job: dict) -> list[str]:
    return [step.get("run", "") for step in job.get("steps", [])]


def _needs(job: dict) -> set[str]:
    needs = job.get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def test_a_job_checks_out_the_hub_and_runs_its_suite() -> None:
    job = _jobs().get("hub-suite")

    assert job is not None, "release.yml has no hub-suite job"
    checkouts = [s.get("with", {}).get("repository") for s in job["steps"]]
    assert "sorenwacker/metaseed-hub" in checkouts
    assert "postgres" in job.get("services", {}), "the hub's tests need a database"
    tests = [run for run in _runs(job) if "pytest" in run]
    assert tests, "no step runs the hub's tests"
    assert "not selenium" in tests[0], (
        "browser tests need a server the release does not start"
    )


def test_the_hub_runs_on_the_wheels_this_release_built() -> None:
    """Not on the metaseed its lockfile pins, which is the previous release."""
    job = _jobs()["hub-suite"]
    runs = _runs(job)
    installed = next(
        (n for n, run in enumerate(runs) if "dist/" in run and "install" in run), None
    )
    tested = next(n for n, run in enumerate(runs) if "pytest" in run)

    assert "release" in _needs(job), "the wheels come from the release job"
    assert installed is not None, (
        "no step installs the built wheels into the hub's environment"
    )
    assert installed < tested
    assert "--no-sync" in runs[tested], (
        "uv run would sync the published metaseed back in"
    )


def test_the_contract_is_regenerated_and_compared() -> None:
    runs = "\n".join(_runs(_jobs()["hub-suite"]))

    assert "scripts/regenerate_hub_contract.py" in runs
    assert "--check" in runs, "the job must compare the names, not rewrite the file"


def test_nothing_is_published_before_the_hub_suite_passes() -> None:
    jobs = _jobs()

    assert "hub-suite" in _needs(jobs["publish"])
    assert "hub-suite" in _needs(jobs["publish-adapter"])


def test_a_hub_branch_named_after_the_tag_is_tested_in_place_of_main() -> None:
    """A release that removes a name hub main uses can pass only on the hub's branch.

    The hub cannot adopt the replacement before it is published, and publishing
    waits for this job, so the hub's change waits on ``metaseed-<tag>``.
    """
    job = _jobs()["hub-suite"]
    hub = next(
        s
        for s in job["steps"]
        if s.get("with", {}).get("repository") == "sorenwacker/metaseed-hub"
    )
    chooser = next(
        (s for s in job["steps"] if "metaseed-${GITHUB_REF_NAME}" in s.get("run", "")),
        None,
    )

    assert chooser is not None, "no step looks for the hub branch named after the tag"
    assert "main" in chooser["run"], "without that branch the job must test main"
    assert hub["with"]["ref"] == "${{ steps." + chooser["id"] + ".outputs.ref }}"
    check = next(r for r in _runs(job) if "regenerate_hub_contract.py" in r)
    assert "HEAD" in check, "the contract check must read the hub commit tested"
