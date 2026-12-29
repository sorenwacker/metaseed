"""Secrets are refused at commit time and searched for in the whole history.

The project rule asks for a secret scan as a pre-commit hook and in CI, over
every tracked file. metaseed had neither until 2026-12-29; the hub had both. See
docs/development/contributing.md, *Code Quality*.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _gitleaks_hook_rev() -> str:
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    repo = next(r for r in config["repos"] if r["repo"].endswith("/gitleaks/gitleaks"))
    assert [h["id"] for h in repo["hooks"]] == ["gitleaks"]
    return str(repo["rev"]).lstrip("v")


def test_commits_are_scanned_for_secrets_before_they_are_made() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", _gitleaks_hook_rev())


def test_ci_scans_the_whole_history_with_the_same_checked_gitleaks() -> None:
    """A history scan covers every tracked file, and secrets deleted since."""
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    job = workflow["jobs"]["secret-scan"]
    assert job["steps"][0]["with"]["fetch-depth"] == 0
    install = next(s for s in job["steps"] if s.get("name") == "Install gitleaks")
    assert install["env"]["GITLEAKS_VERSION"] == _gitleaks_hook_rev()
    assert re.fullmatch(r"[0-9a-f]{64}", install["env"]["GITLEAKS_SHA256"])
    assert "sha256sum -c" in install["run"]
    scan = next(s for s in job["steps"] if s.get("name") == "Scan the history")
    assert '"$RUNNER_TEMP/gitleaks" git ' in scan["run"]
    assert "continue-on-error" not in job and "continue-on-error" not in scan
