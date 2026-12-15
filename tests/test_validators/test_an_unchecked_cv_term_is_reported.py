"""A CV accession nobody could check is reported, not passed (#702).

`validate_cv_terms` kept only invalid verdicts and dropped *not checked* ones,
so during an OLS outage every PRIDE and MetaboLights dataset was reported CV
compliant although no accession had been looked up. The dataset validator
reported the same outage as warnings: two term-checking validators, two
answers. One function now turns a verdict into a finding, for both.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from typer.testing import CliRunner

from metaseed.validators.cv import validate_cv_terms

SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"
PACKAGES = Path(__file__).resolve().parents[2] / "packages"


class _Unreachable:
    """A term source that cannot be asked."""

    def get_term_sync(self, term_id: str) -> None:
        raise ConnectionError("the ontology service did not answer")


def test_an_accession_that_could_not_be_checked_is_reported() -> None:
    from metaseed.services.terms import TermRouter

    findings = validate_cv_terms(
        [("Sample[0].organism_term", "NCBITaxon:9606")],
        service=TermRouter([_Unreachable()]),
    )

    assert [(f.field, f.rule, f.kind) for f in findings] == [
        ("Sample[0].organism_term", "cv_compliance_not_checked", "not_checked")
    ], findings
    assert not findings[0].blocks


def test_metaseed_validate_lists_it_without_failing(tmp_path, term_sources) -> None:
    from metaseed.cli.app import app

    term_sources(_Unreachable())
    sample = tmp_path / "sample.yaml"
    sample.write_text(
        yaml.safe_dump(
            {
                "name": "S1",
                "organism": "Homo sapiens",
                "organism_term": "NCBITaxon:9606",
            }
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        app,
        [
            "validate",
            str(sample),
            "--entity",
            "Sample",
            "--profile",
            "metabolights",
            "--version",
            "1.0",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "Not checked" in result.output, result.output
    assert "organism_term" in result.output, result.output


def test_only_one_function_turns_a_verdict_into_a_finding() -> None:
    """A validator reading a verdict itself is how the two answers diverged."""
    allowed = SRC / "validators" / "term_finding.py"
    roots = [SRC / "validators", *PACKAGES.glob("*/src")]
    offenders = [
        str(path)
        for root in roots
        for path in sorted(root.rglob("*.py"))
        if path != allowed
        and (
            ".is_problem" in path.read_text()
            or "Outcome.NOT_CHECKED" in path.read_text()
        )
    ]

    assert not offenders, (
        "these read a term verdict themselves instead of calling term_finding:\n  "
        + "\n  ".join(offenders)
    )
