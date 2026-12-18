"""Every lint exception names its reason, and none outlives its cause (#626).

A rule switched off without a reason erodes like any ungated rule: the global
``S101`` ignore, written for the tests, hid 26 asserts in library code. The
inline form is ``# noqa: CODE[, CODE] - reason``; a rule in the ``ignore``
array of ``pyproject.toml`` carries its reason in the comment beside it and
must still hide at least one hit.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOQA = re.compile(r"#\s*noqa\b(?P<rest>.*)$")
STATED = re.compile(r"^: [A-Z]+[0-9]+(?:, [A-Z]+[0-9]+)* - \S")
IGNORED = re.compile(r'^\s*"(?P<code>[A-Z]+[0-9]+)",\s*(?:#\s*(?P<reason>.*))?$')


def _library_sources() -> list[Path]:
    roots = [ROOT / "src", *sorted(ROOT.glob("packages/*/src")), ROOT / "scripts"]
    return [path for root in roots for path in sorted(root.rglob("*.py"))]


def _ignored_rules() -> dict[str, str]:
    """The ``[tool.ruff.lint] ignore`` array: rule code -> the reason beside it."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("\n[tool.ruff.lint]\n", 1)[1]
    block = block.split("\nignore = [\n", 1)[1].split("\n]", 1)[0]
    return {
        m["code"]: (m["reason"] or "").strip()
        for line in block.splitlines()
        if (m := IGNORED.match(line))
    }


def test_every_inline_suppression_names_its_rule_and_reason() -> None:
    bare = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in _library_sources()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if (m := NOQA.search(line)) and not STATED.match(m["rest"])
    ]

    assert bare == []


def test_the_ignore_list_is_read() -> None:
    """Guards the parser: an empty result would pass both tests below."""
    assert "E501" in _ignored_rules()


def test_every_ignored_rule_states_its_reason() -> None:
    assert [code for code, reason in _ignored_rules().items() if not reason] == []


def test_every_ignored_rule_still_hides_a_hit() -> None:
    rules = _ignored_rules()
    found = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--exit-zero",
            "--output-format",
            "json",
            "--select",
            ",".join(rules),
            "--config",
            "lint.ignore = []",
            str(ROOT),
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
    )
    hits = Counter(entry["code"] for entry in json.loads(found.stdout))

    assert [code for code in rules if not hits[code]] == []


def test_only_registrars_exceed_the_complexity_limit() -> None:
    """A ``C901`` exception is allowed on a route or tool registrar only (#629).

    A registrar's count is the sum of the handlers defined inside it, so it
    measures nothing of its own; any other function over the limit is split.
    """
    excepted = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in _library_sources()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if (m := NOQA.search(line))
        and "C901" in m["rest"]
        and not line.lstrip().startswith("def register_")
    ]

    assert excepted == []
