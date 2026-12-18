"""The comparison report leads with what breaks a dataset (#768).

The report of ``metaseed compare`` and the web interface's downloads came from
the N-way comparator: for MIAPPE 1.1 -> 1.2 about 150 rows of codename changes,
with nothing saying which change breaks a dataset, and the CLI's summary line in
the redirected report. Two profiles are now reported from ``compare_specs``, the
comparison the save check and the MCP ``spec_compare`` tool use.
"""

from __future__ import annotations

import csv
import io
import re

from typer.testing import CliRunner

from metaseed.specs.compare import compare_specs
from metaseed.specs.loader import SpecLoader
from metaseed.specs.merge import comparison_report

_OLD, _NEW = ("miappe", "1.1"), ("miappe", "1.2")
_TYPE_CHANGE = (
    "Environment.parameter_accession_number type changed from ontology_term to string"
)


def _comparison():
    loader = SpecLoader()
    return compare_specs(
        loader.load_profile(version="1.1", profile="miappe"),
        loader.load_profile(version="1.2", profile="miappe"),
    )


def test_two_versions_lead_with_the_bump_and_the_breaking_changes() -> None:
    report = comparison_report([_OLD, _NEW], "markdown")

    assert report.startswith("# miappe/1.1 → miappe/1.2\n")
    assert "Required: **major**" in report
    assert _TYPE_CHANGE in report
    headings = [
        report.index("## Version bump"),
        report.index("## Breaking changes (6)"),
        report.index("## Compatible changes"),
        report.index("## Metadata changes"),
    ]
    assert headings == sorted(headings)


def test_metadata_changes_are_counted_not_listed() -> None:
    report = comparison_report([_OLD, _NEW], "markdown")

    assert re.search(r"^\| codename \| \d{3} \|$", report, re.MULTILINE)
    assert report.count("codename") == 1
    assert len(report.splitlines()) < 100


def test_the_declared_bump_is_judged() -> None:
    report = comparison_report([_OLD, _NEW], "markdown")

    assert "Declared by the version numbers: minor, which is not enough." in report


def test_two_different_profiles_need_no_bump() -> None:
    report = comparison_report([("miappe", "1.1"), ("isa", "1.0")], "markdown")

    assert "miappe and isa are different profiles, so no version bump applies." in (
        report
    )
    assert "Required:" not in report


def test_a_profile_compared_with_itself_says_so() -> None:
    report = comparison_report([_NEW, _NEW], "markdown")

    assert "The two profiles have the same content." in report


def test_the_csv_has_one_row_per_change() -> None:
    rows = list(csv.reader(io.StringIO(comparison_report([_OLD, _NEW], "csv"))))

    assert rows[0] == ["target", "kind", "compatibility", "attribute", "old", "new"]
    assert len(rows) - 1 == len(_comparison().changes)
    assert [
        "Environment.parameter_accession_number",
        "field_type_changed",
        "breaking",
        "",
        "ontology_term",
        "string",
    ] in rows


def test_the_html_holds_the_same_sections() -> None:
    report = comparison_report([_OLD, _NEW], "html")

    assert "<h2>Breaking changes (6)</h2>" in report
    assert _TYPE_CHANGE in report


def test_the_cli_writes_only_the_report_to_standard_output() -> None:
    from metaseed.cli.app import app

    result = CliRunner().invoke(app, ["compare", "miappe/1.1", "miappe/1.2"])

    assert result.exit_code == 0, result.output
    assert result.stdout.rstrip("\n") == comparison_report([_OLD, _NEW], "markdown")
    assert "Compared 2 profiles" in result.stderr


def test_the_web_download_is_the_same_report() -> None:
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.ui.app import create_app

    client = TestClient(create_app(AppState()))

    response = client.get("/explore/report/markdown/miappe/1.1,miappe/1.2")

    assert response.status_code == 200
    assert response.text == comparison_report([_OLD, _NEW], "markdown")


def test_three_profiles_keep_the_matrix_with_a_legend() -> None:
    report = comparison_report(
        [("metabolights", "1.0"), ("metabolights", "1.1"), ("miappe", "1.2")],
        "markdown",
    )

    assert "**Status:** `=` the same in every profile" in report
    assert "| Fields not in every profile |" in report
    assert re.search(
        r"^\| sample \| \+ \| only in metabolights/1\.1", report, re.MULTILINE
    )
