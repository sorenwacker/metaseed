"""The interactive help is built as text and printed once (#626).

Building it as a string makes it testable without capturing stdout, and leaves
one print per method: the only place library code writes to the terminal.
"""

from __future__ import annotations

import pytest

from metaseed.facade import ProfileFacade


@pytest.fixture(scope="module")
def facade() -> ProfileFacade:
    return ProfileFacade("miappe", "1.1")


def test_entity_help_prints_its_text(facade: ProfileFacade, capsys) -> None:
    facade.Investigation.help()

    printed = capsys.readouterr().out
    assert printed == facade.Investigation.help_text() + "\n"
    assert "--- Required Fields" in printed


def test_entity_example_prints_its_text(facade: ProfileFacade, capsys) -> None:
    facade.Investigation.example()

    printed = capsys.readouterr().out
    assert printed == facade.Investigation.example_text() + "\n"
    assert "Investigation.create(" in printed


def test_profile_help_prints_its_text(facade: ProfileFacade, capsys) -> None:
    facade.help()

    printed = capsys.readouterr().out
    assert printed == facade.help_text() + "\n"
    assert "Usage:" in printed
