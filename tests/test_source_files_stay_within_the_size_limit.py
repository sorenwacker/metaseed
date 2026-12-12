"""No source file exceeds 1000 lines — as a test, not as prose.

The limit is a project rule that nothing enforced, so it drifted unnoticed:
`validators/dataset.py` was already at 1003 lines when the 260816 review
counted it, and remediation added 15 more before anyone looked. A rule with no
gate erodes; this is the gate.

The plugin distributions under ``packages/`` are source too. When they moved
there (ADR 007) the gate kept reading only ``src/metaseed``, and
``metaseed/seek/placement.py`` grew to 1044 lines unseen.

Stylesheets, scripts and templates are source as well, and nothing read them:
``ui/static/css/style.css`` reached 6279 lines. It is the one exception, capped
at that length until it is split (#632); every other one is held to the limit.

Tests are excluded deliberately. A long test file is a list of cases, which is
what it should be; a long source file is a module doing several jobs. Profile
specifications are data, the standards' own content, and are not counted.
"""

from __future__ import annotations

from pathlib import Path

LIMIT = 1000
ROOT = Path(__file__).resolve().parent.parent
SOURCE_SUFFIXES = (".py", ".css", ".js", ".html")
CAPPED = {"src/metaseed/ui/static/css/style.css": 6279}
"""Files over the limit, each held at its length until it is split (#632)."""


def _source_dirs() -> list[Path]:
    """The core's source and every workspace package's."""
    return [ROOT / "src", *sorted(ROOT.glob("packages/*/src"))]


def test_every_workspace_package_is_scanned() -> None:
    packages = sorted(p.name for p in ROOT.glob("packages/*") if p.is_dir())
    scanned = {d.parent.name for d in _source_dirs()[1:]}

    assert packages and set(packages) == scanned, (packages, scanned)


def _line_counts() -> dict[str, int]:
    return {
        str(path.relative_to(ROOT)): len(path.read_text().splitlines())
        for source in _source_dirs()
        for path in sorted(source.rglob("*"))
        if path.suffix in SOURCE_SUFFIXES
    }


def test_stylesheets_scripts_and_templates_are_counted() -> None:
    """Guards the scan: without these suffixes the gate passes vacuously."""
    counted = {Path(name).suffix for name in _line_counts()}

    assert {".css", ".js", ".html"} <= counted


def test_no_source_file_exceeds_the_limit() -> None:
    counts = _line_counts()
    offenders = {name: n for name, n in counts.items() if n > CAPPED.get(name, LIMIT)}

    assert not offenders, (
        f"files over {LIMIT} lines: {offenders}. Split the module rather than "
        "raising the limit — the rule is what keeps one file from doing "
        "several jobs."
    )


def test_a_capped_file_is_still_over_the_limit() -> None:
    """A cap whose file was split (or removed) is a stale exception."""
    counts = _line_counts()
    stale = [name for name in CAPPED if counts.get(name, 0) <= LIMIT]

    assert not stale, f"no longer over {LIMIT} lines, drop the cap: {stale}"
