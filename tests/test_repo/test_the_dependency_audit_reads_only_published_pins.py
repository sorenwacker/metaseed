"""The dependency audit checks the third-party pins and fails when it cannot (#504).

Since the plugin split (#482) the export also listed the workspace's own
distributions, among them an exact pin on ``metaseed`` whose version a shallow
checkout reports as ``0.1.dev1``. pip-audit asked PyPI for that version, found
none, and stopped before auditing anything; the job was advisory, so the run
looked like an ordinary vulnerability warning. The export now leaves the
workspace out, the audit reads the pins without resolving them, and only the
audit step, not the export, is advisory.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
_AUDIT = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())[
    "jobs"
]["audit"]


def _step(name: str) -> dict:
    return next(s for s in _AUDIT["steps"] if s.get("name") == name)


def _export_command() -> list[str]:
    run = _step("Export the third-party dependency pins")["run"]
    return shlex.split(run.replace("\\\n", " "))


def test_the_export_lists_no_distribution_of_this_workspace(tmp_path: Path) -> None:
    command = _export_command()
    output = command[command.index("--output-file") + 1]
    command[command.index("--output-file") + 1] = str(tmp_path / output)
    subprocess.run(command, cwd=ROOT, check=True, capture_output=True)
    lines = (tmp_path / output).read_text().splitlines()
    requirements = [
        line for line in lines if line and not line.lstrip().startswith("#")
    ]
    assert requirements, "the export lists nothing to audit"
    local = [
        line for line in requirements if line.startswith(("-e ", "./", "metaseed"))
    ]
    assert not local, local


def test_the_audit_reads_the_pins_without_resolving_them() -> None:
    run = _step("Audit dependencies for known vulnerabilities")["run"]
    assert "--no-deps" in run
    assert "--disable-pip" in run


def test_only_the_audit_step_is_advisory() -> None:
    """A failed export stops the job; a reported vulnerability does not."""
    assert not _AUDIT.get("continue-on-error")
    assert not _step("Export the third-party dependency pins").get("continue-on-error")
    assert (
        _step("Audit dependencies for known vulnerabilities")["continue-on-error"]
        is True
    )
