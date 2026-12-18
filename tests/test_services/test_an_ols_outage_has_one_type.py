"""Every OLS outage raises one type a caller can catch (#835, review R092).

A term lookup raised ``OntologyServiceError``, a plain ``Exception``, while a
search or the ontology listing raised ``TermSourceUnavailableError``: a caller
catching the outage type let a lookup's outage through as an error.
"""

from __future__ import annotations

import httpx
import pytest

import metaseed.services.ontology as ontology_module
from metaseed.services.ontology import OntologyService
from metaseed.services.term_check import TermSourceUnavailableError


class _Unreachable:
    def __init__(self, *args: object, **kwargs: object) -> None:
        pass

    def __enter__(self) -> _Unreachable:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def get(self, *args: object, **kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("unreachable")


def test_a_term_lookup_outage_is_a_term_source_outage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ontology_module.httpx, "Client", _Unreachable)

    with pytest.raises(TermSourceUnavailableError):
        OntologyService().get_term_sync("PATO:0000001")
