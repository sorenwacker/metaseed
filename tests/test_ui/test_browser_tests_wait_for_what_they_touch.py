"""Browser tests wait for an element to be shown before acting on it (#826).

An element can be in the DOM before the page shows it: a table swapping in, a
panel filled and then revealed. A test that waits for presence and then clicks
or types passes on an idle machine and fails under parallel runs ("element not
interactable"). A presence wait is kept only where nothing acts on the element
as a person would, and each such file is listed here with its reason and count.
"""

from __future__ import annotations

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]

PRESENCE_WAITS_KEPT = {
    "tests/test_ui/test_selenium.py": (
        1,
        "the optional-section toggle is located to read its state, which "
        "the test checks itself",
    ),
    "tests/test_ui/test_validation_selenium.py": (
        2,
        "the click helper clicks through JavaScript, which needs no visible "
        "target; the optional-section toggle is located to read its state",
    ),
    "tests/test_ui/test_seek_selenium.py": (
        1,
        "the empty spec editor is a page-loaded marker before scripted "
        "requests; it has no size, so it is never shown",
    ),
    "tests/test_ui/selenium/test_file_creation.py": (
        1,
        "the click helper clicks through JavaScript, which needs no visible target",
    ),
    "tests/test_ui/test_spec_builder_selenium.py": (
        2,
        "the editor and the identifier checkbox are measured by script, not "
        "clicked or typed into",
    ),
    "tests/test_ui/test_suggestions_in_a_table_are_seen_selenium.py": (
        1,
        "the suggestion is measured by script, not clicked: the defect is a "
        "list present in the page and cut off by the table",
    ),
    "packages/metaseed-seek/tests/test_seek/test_import_selenium.py": (
        3,
        "pages a real SEEK instance renders on the server (login, project "
        "list, the Data Station upload form), whose elements are shown when "
        "present; the test runs only against a live SEEK",
    ),
}


def _browser_test_files() -> list[Path]:
    return sorted(
        path
        for base in (_ROOT / "tests", _ROOT / "packages")
        for path in base.rglob("*.py")
        if "selenium" in path.read_text(encoding="utf-8")
        and path.name != Path(__file__).name
    )


def test_a_presence_wait_is_kept_only_with_its_reason() -> None:
    found = {
        str(path.relative_to(_ROOT)): path.read_text(encoding="utf-8").count(
            "presence_of_element_located"
        )
        for path in _browser_test_files()
    }
    found = {name: n for name, n in found.items() if n}

    assert found == {name: n for name, (n, _why) in PRESENCE_WAITS_KEPT.items()}
