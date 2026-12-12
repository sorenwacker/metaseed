"""No source file exceeds 1000 lines — as a test, not as prose.

The limit is a project rule that nothing enforced, so it drifted unnoticed:
`validators/dataset.py` was already at 1003 lines when the 260816 review
counted it, and remediation added 15 more before anyone looked. A rule with no
gate erodes; this is the gate.

The plugin distributions under ``packages/`` are source too. When they moved
there (ADR 007) the gate kept reading only ``src/metaseed``, and
``metaseed/seek/placement.py`` grew to 1044 lines unseen.

Tests are excluded deliberately. A long test file is a list of cases, which is
what it should be; a long source file is a module doing several jobs.
"""

from __future__ import annotations

from pathlib import Path

LIMIT = 1000
ROOT = Path(__file__).resolve().parent.parent


def _source_dirs() -> list[Path]:
    """The core's source and every workspace package's."""
    return [ROOT / "src", *sorted(ROOT.glob("packages/*/src"))]


def test_every_workspace_package_is_scanned() -> None:
    packages = sorted(p.name for p in ROOT.glob("packages/*") if p.is_dir())
    scanned = {d.parent.name for d in _source_dirs()[1:]}

    assert packages and set(packages) == scanned, (packages, scanned)


def test_no_source_file_exceeds_the_limit() -> None:
    oversized = {
        str(path.relative_to(ROOT)): len(path.read_text().splitlines())
        for source in _source_dirs()
        for path in sorted(source.rglob("*.py"))
    }
    offenders = {name: n for name, n in oversized.items() if n > LIMIT}

    assert not offenders, (
        f"files over {LIMIT} lines: {offenders}. Split the module rather than "
        "raising the limit — the rule is what keeps one file from doing "
        "several jobs."
    )
