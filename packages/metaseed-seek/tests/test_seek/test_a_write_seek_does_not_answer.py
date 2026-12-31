"""A write SEEK does not answer in time may have been saved all the same (#907).

On a freshly started SEEK the first ISA Assay took 32.7 s; the client waited
30 s, reported a timeout and went on, and SEEK created the Assay, which no push
result named. Writes wait longer, and one still unanswered says that SEEK may
have saved the record, and the push report that a second push reuses it
(docs/architecture/seek-isa-compliance.md).
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from metaseed.seek import client as client_module
from metaseed.seek.client import WRITE_TIMEOUT, SeekClient
from metaseed.seek.errors import SeekWriteUnanswered
from metaseed.seek.sync import sync_dataset_to_seek

from .test_sync import _dataset, _FakeSeek


def _never_answers(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("timed out", request=request)


def _client() -> SeekClient:
    transport = httpx.MockTransport(_never_answers)
    return SeekClient(
        "http://seek.test", http_client=httpx.Client(transport=transport, timeout=120.0)
    )


def test_an_unanswered_create_says_seek_may_have_saved_it() -> None:
    with pytest.raises(SeekWriteUnanswered) as raised:
        _client().create_investigation(title="test-trial", project_id="1")

    assert str(raised.value) == (
        "SEEK did not answer within 120 seconds, so it may have saved the record "
        "all the same"
    )
    assert raised.value.__notes__ == ["POST /investigations"]


def test_an_unanswered_read_is_a_plain_timeout() -> None:
    """A read changes nothing on SEEK, so there is nothing it may have saved."""
    with pytest.raises(httpx.ReadTimeout) as raised:
        _client().get("/investigations/1")

    assert not isinstance(raised.value, SeekWriteUnanswered)


def test_a_write_waits_longer_than_a_read(monkeypatch: pytest.MonkeyPatch) -> None:
    waited: dict[str, Any] = {}

    class _Recorded(httpx.Client):
        def __init__(self, *, timeout: float) -> None:
            super().__init__(transport=httpx.MockTransport(self._answer))
            self._waits = timeout

        def _answer(self, request: httpx.Request) -> httpx.Response:
            waited[request.method] = self._waits
            return httpx.Response(200, json={"data": {"id": "7"}})

    monkeypatch.setattr(client_module.httpx, "Client", _Recorded)
    seek = SeekClient("http://seek.test")

    seek.get("/investigations/7")
    seek.create_investigation(title="test-trial", project_id="1")

    assert waited == {"GET": 30.0, "POST": WRITE_TIMEOUT}
    assert WRITE_TIMEOUT == 120.0


class _UnansweredAssays(_FakeSeek):
    def create_isa_assay(self, **_kwargs: Any) -> str:
        raise SeekWriteUnanswered(
            "POST", "/isa_assays", 120.0, httpx.Request("POST", "http://seek.test")
        )


def test_the_push_report_says_to_push_again() -> None:
    result = sync_dataset_to_seek(_UnansweredAssays(), _dataset(), project_id="1")

    assert result.errors
    assert {message for _, message in result.errors} == {
        "SEEK did not answer within 120 seconds, so it may have saved the record "
        "all the same. Push again: a second push finds it by its title and reuses it."
    }
