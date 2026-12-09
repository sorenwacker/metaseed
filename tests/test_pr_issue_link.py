"""A pull request names the issue it closes, the step it is part of, or that it has none.

Merged pull requests that named no issue left their fixed issues open (#510).
``scripts/check_pr_issue_link.py`` fails a description without ``Closes #N``,
``Part of #N`` or a ``No issue`` line; the ``issue-link`` workflow runs it.
See docs/development/contributing.md, *Linking a pull request to its issue*.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_pr_issue_link.py"
WORKFLOW = ROOT / ".github" / "workflows" / "issue-link.yml"
TEMPLATE = ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"


def _check():
    spec = importlib.util.spec_from_file_location("check_pr_issue_link", SCRIPT)
    assert spec is not None and spec.loader is not None, f"{SCRIPT} is missing"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.issue_link_problem


@pytest.mark.parametrize(
    "body",
    [
        "Closes #510",
        "Adds the check.\n\ncloses #12",
        "Fixes #7 and the docs.",
        "Resolves #7",
        "Resolved sorenwacker/metaseed#7",
        "Part of #482: step 3.",
        "No issue",
        "Release 0.79.0.\n\nNo issue.",
    ],
)
def test_a_description_that_names_its_issue_passes(body: str) -> None:
    assert _check()(body, "feature-branch") is None


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Adds the check.",
        "See #510",
        "Closes the gap in #510",
        "There is no issue with the parser.",
        "Closes #(issue number)",
    ],
)
def test_a_description_that_names_no_issue_fails(body: str) -> None:
    problem = _check()(body, "feature-branch")
    assert problem is not None
    assert "Closes #N" in problem


@pytest.mark.parametrize(
    "branch", ["renovate/filelock-4.x", "dependabot/uv/filelock-4.3.0"]
)
def test_an_update_bot_branch_is_exempt(branch: str) -> None:
    assert _check()("Bumps filelock.", branch) is None


def test_the_unedited_template_does_not_pass() -> None:
    assert _check()(TEMPLATE.read_text(), "feature-branch") is not None


def test_ci_runs_the_check_on_pull_requests() -> None:
    workflow = yaml.safe_load(WORKFLOW.read_text())
    job = workflow["jobs"]["issue-link"]
    run = " ".join(step.get("run", "") for step in job["steps"])
    assert "scripts/check_pr_issue_link.py" in run
    assert job["if"] == "github.event_name == 'pull_request'"
    # PyYAML reads the key `on` as True.
    assert "edited" in workflow[True]["pull_request"]["types"]
    checkout = job["steps"][0]["with"]
    assert checkout["repository"] == "sorenwacker/metaseed"
    assert "metaseed-ref" in workflow[True]["workflow_call"]["inputs"]
    env = job["steps"][-1]["env"]
    assert env["PR_BODY"] == "${{ github.event.pull_request.body }}"
    assert env["HEAD_REF"] == "${{ github.head_ref }}"
