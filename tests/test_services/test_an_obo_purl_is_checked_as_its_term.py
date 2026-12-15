"""An OBO PURL is checked against OLS as the term it names (#680).

The check accepts ``http://purl.obolibrary.org/obo/PO_0009005`` as a term of
``po``. The OLS adapter read the prefix itself, took ``http``, asked OLS about
a term that does not exist, and the check reported a valid value as not a
term of its ontology. It also read ``CO_321_0000123`` as a ``co`` term where
the check reads ``co_321``.
"""

from __future__ import annotations

from urllib.parse import quote

import httpx
import pytest

from metaseed.services import ontology as ontology_module
from metaseed.services.ontology import OntologyService
from metaseed.services.term_check import Outcome, check_term

PURL = "http://purl.obolibrary.org/obo/PO_0009005"
BASE = "https://ols.example.org/api"


def _term_path(ontology: str, iri: str) -> str:
    return f"/api/ontologies/{ontology}/terms/{quote(quote(iri, safe=''), safe='')}"


#: What the fake OLS holds: an ontology's own page and each term's page.
_PAGES = {
    "/api/ontologies/po": {"ontologyId": "po"},
    "/api/ontologies/co_321": {"ontologyId": "co_321"},
    _term_path("po", PURL): {"obo_id": "PO:0009005", "label": "root", "iri": PURL},
    _term_path("co_321", "http://purl.obolibrary.org/obo/CO_321_0000123"): {
        "obo_id": "CO_321:0000123",
        "label": "plant height",
    },
}


@pytest.fixture
def asked(monkeypatch) -> list[str]:
    """Serve ``_PAGES`` in place of OLS and record every path asked for."""
    paths: list[str] = []

    def _answer(request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode().split("?")[0]
        paths.append(path)
        page = _PAGES.get(path)
        return httpx.Response(200, json=page) if page else httpx.Response(404)

    transport = httpx.MockTransport(_answer)
    real_client = httpx.Client

    def _client(*args, **kwargs) -> httpx.Client:
        return real_client(*args, transport=transport, **kwargs)

    def _get(url: str, **kwargs) -> httpx.Response:
        with _client(**kwargs) as client:
            return client.get(url)

    monkeypatch.setattr(ontology_module.httpx, "Client", _client)
    monkeypatch.setattr(ontology_module.httpx, "get", _get)
    return paths


def test_a_purl_is_a_term_of_its_ontology(asked) -> None:
    verdict = check_term(PURL, ["po"], source=OntologyService(base_url=BASE))

    assert verdict.outcome is Outcome.OK, (verdict, asked)


def test_the_curie_of_the_same_term_is_one_too(asked) -> None:
    verdict = check_term("PO:0009005", ["po"], source=OntologyService(base_url=BASE))

    assert verdict.outcome is Outcome.OK, (verdict, asked)


def test_an_underscored_id_is_asked_of_the_ontology_the_check_reads(asked) -> None:
    term = OntologyService(base_url=BASE).get_term_sync("CO_321_0000123")

    assert term is not None, asked
    assert term.label == "plant height"
