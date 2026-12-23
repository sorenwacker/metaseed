"""The dependency-update configuration is Renovate on the best-practices preset.

Dependabot cannot update ``uv.lock``, so its PRs left the lockfile -- what CI
and installs actually use -- untouched. Renovate's ``pep621`` manager reads
``pyproject.toml`` and regenerates it, and ``config:best-practices`` pins Actions to digests and waits out a
release before proposing it. This gate keeps the config parseable and on that
preset, and keeps a Dependabot config from creeping back beside it.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_renovate_extends_best_practices():
    config = json.loads((ROOT / "renovate.json").read_text())
    assert "config:best-practices" in config["extends"]
    assert config.get("lockFileMaintenance", {}).get("enabled") is True


def test_there_is_no_dependabot_config_beside_it():
    assert not (ROOT / ".github" / "dependabot.yml").exists()


def test_renovate_runs_from_this_repositorys_own_workflow():
    """The hosted app never ran here; a workflow we can see does the job.

    It reads the same config, runs on a schedule and on demand, pins the
    action to a commit, and uses a real token: a pull request opened with
    GITHUB_TOKEN triggers no other workflow, so the CI gate would never report
    on an update and auto-merge could never fire.
    """
    workflow = (ROOT / ".github" / "workflows" / "renovate.yml").read_text()
    assert "renovatebot/github-action@" in workflow
    assert "configurationFile: renovate.json" in workflow
    assert "schedule:" in workflow and "workflow_dispatch:" in workflow
    assert "token: ${{ secrets.RENOVATE_TOKEN }}" in workflow
    assert "GITHUB_TOKEN" not in workflow.split("token: ")[1].splitlines()[0]
    import re

    assert all(
        re.search(r"@[0-9a-f]{40} # v", line)
        for line in workflow.splitlines()
        if "uses:" in line
    ), "every action is pinned to a commit"


#: Renovate's validator, as both workflows run it.
VALIDATE = "renovate-config-validator --strict renovate.json"


def test_the_config_is_validated_on_every_change_and_before_every_run():
    """Renovate ends its run on an invalid config and still finishes green, so
    an invalid setting stopped every update for months unnoticed
    (sorenwacker/metaseed-hub#145)."""
    import yaml

    workflows = ROOT / ".github" / "workflows"
    check = yaml.safe_load((workflows / "renovate-config.yml").read_text())
    triggers = check.get("on") or check.get(True)
    assert "renovate.json" in triggers["pull_request"]["paths"]
    assert VALIDATE in (workflows / "renovate-config.yml").read_text()

    steps = yaml.safe_load((workflows / "renovate.yml").read_text())["jobs"][
        "renovate"
    ]["steps"]
    runs = [step.get("run", "") for step in steps]
    validated = next(i for i, run in enumerate(runs) if VALIDATE in run)
    renovated = next(
        i
        for i, step in enumerate(steps)
        if "renovatebot/github-action" in step.get("uses", "")
    )
    assert validated < renovated


def test_every_rule_names_a_manager_renovate_has():
    """``uv`` is not a Renovate manager; ``pep621`` reads pyproject.toml and uv.lock."""
    config = json.loads((ROOT / "renovate.json").read_text())
    named = {
        m for rule in config["packageRules"] for m in rule.get("matchManagers", [])
    }
    assert "uv" not in named, named


def test_a_run_that_cannot_write_fails():
    """A token without write access passed every run (metaseed-hub#386).

    Renovate logs a branch it could not push and a dashboard it could not
    create as warnings and exits 0, so the run reads its own log and fails.
    """
    workflow = (ROOT / ".github" / "workflows" / "renovate.yml").read_text()
    assert "LOG_FILE: /tmp/renovate.log" in workflow
    assert "LOG_FILE_LEVEL: warn" in workflow
    assert "LOG_FILE" in workflow.split("env-regex:", 1)[-1].splitlines()[0], (
        "the action passes only the variables env-regex names into Renovate's container"
    )
    for refusal in (
        "Error updating branch",
        "Could not ensure issue",
        "status code 403",
    ):
        assert refusal in workflow, f"the run does not fail on {refusal!r}"
