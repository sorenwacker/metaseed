"""An OLS outage is reported at once, not asked again for every term (#773).

``OntologyService`` did not remember that OLS had not answered. Validate on a
dataset naming 30 terms sent 30 failing requests on every click; past 60 in a
minute the rate limiter slept while holding its lock, so every lookup in the
process waited, and against a slow OLS each term waited up to 30 seconds.
"""

from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest

from metaseed.services import ontology as ontology_module
from metaseed.services.ontology import OntologyService, OntologyServiceError
from metaseed.services.term_check import TermSourceUnavailableError


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every request the service makes; each is refused."""
    made: list[str] = []

    def refuse(request: httpx.Request) -> httpx.Response:
        made.append(str(request.url))
        raise httpx.ConnectError("connection refused", request=request)

    real_client = httpx.Client

    def client(*args: object, **kwargs: object) -> httpx.Client:
        return real_client(*args, transport=httpx.MockTransport(refuse), **kwargs)

    monkeypatch.setattr(ontology_module.httpx, "Client", client)
    return made


def _every_lookup(service: OntologyService) -> None:
    """One call of each kind of lookup; each says it could not ask."""
    with pytest.raises(OntologyServiceError):
        service.get_term_sync("PO:0009005")
    with pytest.raises(TermSourceUnavailableError):
        service.search_sync("leaf-outage-probe", ontology="po")
    with pytest.raises(TermSourceUnavailableError):
        service.list_ontologies_sync()
    assert service.is_within_sync("PO:0025034", "PO:0009011") is None
    assert service.has_ontology_sync("po") is None


def test_after_one_failed_request_no_lookup_asks_again(requests) -> None:
    service = OntologyService(base_url="http://ols.invalid/api")

    _every_lookup(service)

    assert len(requests) == 1


def test_lookups_in_an_outage_take_no_place_in_the_rate_limit(requests) -> None:
    service = OntologyService(base_url="http://ols.invalid/api", rate_limit=2)

    for _ in range(5):
        with pytest.raises(OntologyServiceError):
            service.get_term_sync("PO:0009005")

    assert len(requests) == 1


def test_after_the_window_the_service_asks_again(
    requests, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = OntologyService(base_url="http://ols.invalid/api")
    now = [1000.0]
    monkeypatch.setattr(ontology_module.time, "monotonic", lambda: now[0])

    with pytest.raises(OntologyServiceError):
        service.get_term_sync("PO:0009005")
    now[0] += ontology_module.OUTAGE_SECONDS + 1
    with pytest.raises(OntologyServiceError):
        service.get_term_sync("PO:0009005")

    assert len(requests) == 2


def test_an_outage_is_logged_once_not_once_per_term(requests, caplog) -> None:
    """Validate on 916 samples naming two taxa logged 2,748 warnings in an
    outage, 1,832 of them with a traceback; on a server whose log handler
    highlights tracebacks, one click took 55 seconds instead of 2 (#910)."""
    from metaseed.services.term_check import Outcome, check_term
    from metaseed.services.terms import TermRouter

    router = TermRouter(sources=[OntologyService(base_url="http://ols.invalid/api")])
    taxa = ["NCBITaxon:4555"] * 5 + ["NCBITaxon:4556"] * 2

    with caplog.at_level(logging.WARNING, logger="metaseed"):
        verdicts = [check_term(taxon, ["ncbitaxon"], source=router) for taxon in taxa]

    assert {verdict.outcome for verdict in verdicts} == {Outcome.NOT_CHECKED}
    logged = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert len(logged) == 1, logged
    assert f"{ontology_module.OUTAGE_SECONDS} seconds" in logged[0]
    assert len(requests) == 1


def test_a_server_error_opens_the_window(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[str] = []

    def unavailable(request: httpx.Request) -> httpx.Response:
        made.append(str(request.url))
        return httpx.Response(503, request=request)

    real_client = httpx.Client
    monkeypatch.setattr(
        ontology_module.httpx,
        "Client",
        lambda *a, **k: real_client(
            *a, transport=httpx.MockTransport(unavailable), **k
        ),
    )
    service = OntologyService(base_url="http://ols.invalid/api")

    _every_lookup(service)

    assert len(made) == 1


def test_one_method_makes_every_request() -> None:
    """The rate limit and the outage window hold only if every request uses them."""
    source = Path(ontology_module.__file__).read_text()

    assert source.count("httpx.Client(") == 1
    assert "httpx.get(" not in source
    assert source.count("_rate_limiter.acquire_sync()") == 1
