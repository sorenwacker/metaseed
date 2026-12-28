"""Library handlers catch what they expect, and nothing else (#620).

Each of these caught every exception and returned a default, so a programming
error read as an ordinary outcome: a pattern that passes, an ontology that is
not hosted, an export without its dropdowns, an entity without its parent.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
import pytest
from tests.engine_of import engine_of


def _ontology_service() -> Any:
    from metaseed.services.ontology import OntologyService

    return OntologyService()


def _ols_answers_with(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
    """Every request the ontology service makes is answered by ``handler``."""
    from metaseed.services import ontology as ontology_module

    real_client = httpx.Client
    monkeypatch.setattr(
        ontology_module.httpx,
        "Client",
        lambda *a, **k: real_client(*a, transport=httpx.MockTransport(handler), **k),
    )


def test_an_ontology_service_that_does_not_answer_could_not_be_asked(
    monkeypatch,
) -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    _ols_answers_with(monkeypatch, down)

    assert _ontology_service().has_ontology_sync("test-onto-down") is None


def test_a_bug_in_asking_the_ontology_service_is_raised(monkeypatch) -> None:
    def broken(_request: httpx.Request) -> httpx.Response:
        raise TypeError("a bug")

    _ols_answers_with(monkeypatch, broken)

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
    from metaseed.specs.loader import SpecLoadError
    from metaseed.workbook.export import _load_spec

    class Unloadable:
        """A client whose profile can no longer be read."""

        profile, version = "test-no-such-profile", "9.9"

        @property
        def profile_spec(self) -> None:
            raise SpecLoadError("Version not found: test-no-such-profile v9.9")

    with caplog.at_level(logging.WARNING, logger="metaseed.workbook.export"):
        assert _load_spec(Unloadable()) is None

    assert "test-no-such-profile" in caplog.text


def test_a_bug_reading_the_specification_for_an_export_is_raised() -> None:
    from metaseed.workbook.export import _load_spec

    with pytest.raises(AttributeError):
        _load_spec(object())


def test_a_failure_finding_the_parent_is_raised_not_read_as_no_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The entity was created without its parent when detection failed (#620).

    The MCP tool's own lookup swallowed the failure; the one lookup left, the
    store's (#736), must not.
    """
    from metaseed.session.state import AppState

    state = AppState(profile="miappe", version="1.2")
    facade = engine_of(state.get_or_create_client())
    helper = facade.get_helper("ObservationUnit")
    reference = next(iter(helper.reference_fields), None)
    assert reference, "ObservationUnit should reference another entity"

    def broken(entity_type: str) -> None:
        raise RuntimeError("a bug")

    # The store's helper getter is injected, so it is replaced on the instance.
    monkeypatch.setattr(facade._store, "_get_helper", broken)
    with pytest.raises(RuntimeError):
        facade.parent_from_references("ObservationUnit", {reference: "test-ref"})


class _FailingSource:
    """A term source whose every question fails, as a broken plugin's would."""

    def __init__(self, *, finds: bool = True) -> None:
        self._finds = finds

    def get_term_sync(self, term_id: str) -> object | None:
        if not self._finds:
            return None
        raise RuntimeError("test source broke on get_term_sync")

    def has_ontology_sync(self, _ontology_id: str) -> bool | None:
        raise RuntimeError("test source broke on has_ontology_sync")

    def is_within_sync(self, _term_id: str, _ancestor: str) -> bool | None:
        raise RuntimeError("test source broke on is_within_sync")


class _KnownTerm(_FailingSource):
    def get_term_sync(self, term_id: str) -> object | None:
        return {"id": term_id, "label": "test term"}


@pytest.mark.parametrize(
    ("source", "within", "question"),
    [
        (_FailingSource(), None, "get_term_sync"),
        (_FailingSource(finds=False), None, "has_ontology_sync"),
        (_KnownTerm(), "TO:0000001", "is_within_sync"),
    ],
)
def test_a_term_source_failing_is_not_checked_and_logged(
    caplog, source: Any, within: str | None, question: str
) -> None:
    """A bug in a source read as "the ontology service did not answer", with
    nothing in the log to tell it from an outage (#620)."""
    from metaseed.services.term_check import Outcome, check_term

    with caplog.at_level(logging.WARNING, logger="metaseed.services.term_check"):
        verdict = check_term("TO:0000002", ["to"], source=source, within=within)

    assert verdict.outcome is Outcome.NOT_CHECKED
    assert f"test source broke on {question}" in caplog.text


def test_a_router_source_failing_to_say_what_it_holds_is_logged(caplog) -> None:
    from metaseed.services.terms import TermRouter

    router = TermRouter(sources=[_FailingSource()])

    with caplog.at_level(logging.WARNING, logger="metaseed.services.terms"):
        assert router.has_ontology_sync("to") is None

    assert "test source broke on has_ontology_sync" in caplog.text


def _hub_client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


_HUB = {"url": "https://hub.test", "token": "msh_test"}


def test_a_hub_that_answers_with_a_page_is_diagnosed() -> None:
    from metaseed.hub.connection import check_connection

    check = check_connection(
        _HUB,
        http_client=_hub_client(lambda _r: httpx.Response(200, text="<html></html>")),
    )

    assert check.ok is False


def test_a_bug_while_checking_the_hub_is_raised() -> None:
    from metaseed.hub.connection import check_connection

    def broken(_request: httpx.Request) -> httpx.Response:
        raise TypeError("a bug")

    with pytest.raises(TypeError):
        check_connection(_HUB, http_client=_hub_client(broken))


def test_a_bug_while_asking_an_old_hub_its_version_is_raised() -> None:
    from metaseed.hub.connection import check_connection

    def old_hub(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/me"):
            return httpx.Response(404, json={"detail": "Not Found"})
        raise TypeError("a bug")

    with pytest.raises(TypeError):
        check_connection(_HUB, http_client=_hub_client(old_hub))
