"""Library handlers catch what they expect, and nothing else (#620).

Each of these caught every exception and returned a default, so a programming
error read as an ordinary outcome: a pattern that passes, an ontology that is
not hosted, an export without its dropdowns, an entity without its parent.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import httpx
import pytest


def test_an_uncompilable_pattern_still_passes() -> None:
    from metaseed.agent.core import _pattern_matches

    assert _pattern_matches("(?<=a)b", "anything") is True


def test_a_failure_other_than_compiling_the_pattern_is_raised(monkeypatch) -> None:
    from metaseed.agent import core

    def broken(_pattern: str) -> Any:
        raise TypeError("a bug")

    monkeypatch.setattr(core, "_pattern_matcher", broken)

    with pytest.raises(TypeError):
        core._pattern_matches("^a$", "a")


def _ontology_service() -> Any:
    from metaseed.services.ontology import OntologyService

    return OntologyService()


def test_an_ontology_service_that_does_not_answer_could_not_be_asked(
    monkeypatch,
) -> None:
    def down(*_args: Any, **_kwargs: Any) -> Any:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", down)

    assert _ontology_service().has_ontology_sync("test-onto-down") is None


def test_a_bug_in_asking_the_ontology_service_is_raised(monkeypatch) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> Any:
        raise TypeError("a bug")

    monkeypatch.setattr(httpx, "get", broken)

    with pytest.raises(TypeError):
        _ontology_service().has_ontology_sync("test-onto-bug")


def test_a_source_failing_to_say_what_it_holds_is_logged(caplog) -> None:
    from metaseed.services.terms import _owns

    class Failing:
        def has_ontology_sync(self, _ontology_id: str) -> bool:
            raise RuntimeError("source down")

    with caplog.at_level(logging.WARNING, logger="metaseed.services.terms"):
        assert _owns(Failing(), "to") is False

    assert "source down" in caplog.text


def test_an_export_without_its_specification_says_why(caplog) -> None:
    from metaseed.ui.services.export import _load_spec

    facade = SimpleNamespace(
        profile_spec=None, profile="test-no-such-profile", version="9.9"
    )

    with caplog.at_level(logging.WARNING, logger="metaseed.ui.services.export"):
        assert _load_spec(facade) is None

    assert "test-no-such-profile" in caplog.text


def test_a_bug_reading_the_specification_for_an_export_is_raised() -> None:
    from metaseed.ui.services.export import _load_spec

    with pytest.raises(AttributeError):
        _load_spec(object())


def test_a_failure_finding_the_parent_is_raised_not_read_as_no_parent() -> None:
    """The entity was created without its parent when detection failed."""
    from metaseed.agent.mcp.tools.entities import _find_parent_from_references
    from metaseed.ui.state import AppState

    class BrokenService:
        def list_entities(self, _entity_type: str) -> dict[str, Any]:
            raise RuntimeError("a bug")

    state = AppState(profile="miappe", version="1.2")
    helper = state.get_or_create_facade().get_helper("ObservationUnit")
    reference = next(iter(helper.reference_fields), None)
    assert reference, "ObservationUnit should reference another entity"

    with pytest.raises(RuntimeError):
        _find_parent_from_references(
            state, "ObservationUnit", {reference: "test-ref"}, BrokenService()
        )
