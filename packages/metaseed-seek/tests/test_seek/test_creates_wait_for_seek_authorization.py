"""A create SEEK refuses while its authorization lags is sent again (#645).

SEEK answers ``can_view?`` from a lookup table its workers update after each
write. A Sample into a Sample Type created moments before was redirected to
``/`` (one in about 230 on 2026-12-12); a Sample linking a fresh Sample was
refused with "includes a new private sample". Nothing is created either way.
"""

from __future__ import annotations

import httpx
import pytest

from metaseed import http_retry
from metaseed.seek import SeekClient
from metaseed.seek.client import SeekApiError

CREATED = {"data": {"id": "7", "type": "samples"}}
LAG_REDIRECT = httpx.Response(302, headers={"Location": "http://seek.test/"})
LAG_PRIVATE = httpx.Response(
    422,
    json={
        "errors": [
            {
                "source": {"pointer": "/data/relationships/linked_samples"},
                "detail": "includes a new private sample",
            }
        ]
    },
)
INVALID = httpx.Response(
    422,
    json={
        "errors": [
            {
                "source": {"pointer": "/data/attributes/title"},
                "detail": "can't be blank",
            }
        ]
    },
)


def _client(answers: list[httpx.Response], sent: list[httpx.Request]) -> SeekClient:
    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        reply = answers.pop(0)
        return httpx.Response(
            reply.status_code, headers=reply.headers, content=reply.content
        )

    transport = httpx.MockTransport(answer)
    return SeekClient("http://seek.test", http_client=httpx.Client(transport=transport))


def _create(client: SeekClient) -> str:
    return client.create_investigation(title="test-investigation", project_id="1")


@pytest.mark.parametrize(
    "lag", [LAG_REDIRECT, LAG_PRIVATE], ids=["redirect", "private"]
)
def test_a_create_refused_while_authorization_lags_is_sent_again(lag) -> None:
    sent: list[httpx.Request] = []

    created = _create(_client([lag, lag, httpx.Response(200, json=CREATED)], sent))

    assert created == "7"
    assert len(sent) == 3


def test_a_lag_that_outlasts_the_tries_is_reported() -> None:
    sent: list[httpx.Request] = []

    with pytest.raises(SeekApiError) as raised:
        _create(_client([LAG_REDIRECT] * 10, sent))

    assert len(sent) == 4
    assert raised.value.status_code == 302


def test_any_other_refusal_fails_at_once() -> None:
    sent: list[httpx.Request] = []

    with pytest.raises(SeekApiError):
        _create(_client([INVALID, httpx.Response(200, json=CREATED)], sent))

    assert len(sent) == 1


def test_the_pauses_give_seek_s_job_runner_time(monkeypatch) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(http_retry, "pause", pauses.append)

    with pytest.raises(SeekApiError):
        _create(_client([LAG_REDIRECT] * 10, []))

    assert pauses == [2, 4, 8]


FORBIDDEN = httpx.Response(403, json={"errors": [{"title": "Forbidden"}]})
SAMPLE_TYPE = {"data": {"id": "19", "type": "sample_types"}}


def test_a_read_forbidden_while_authorization_lags_is_tried_again() -> None:
    """Seen 2026-12-13: importing a study just pushed, SEEK forbade a fresh Sample Type."""
    sent: list[httpx.Request] = []
    client = _client([FORBIDDEN, httpx.Response(200, json=SAMPLE_TYPE)], sent)

    assert client.get("/sample_types/19") == SAMPLE_TYPE
    assert len(sent) == 2


def test_a_read_still_forbidden_after_the_tries_is_reported() -> None:
    sent: list[httpx.Request] = []

    with pytest.raises(SeekApiError) as raised:
        _client([FORBIDDEN] * 10, sent).get("/sample_types/19")

    assert raised.value.status_code == 403
    assert len(sent) == 4


def test_a_missing_record_is_reported_at_once() -> None:
    sent: list[httpx.Request] = []

    with pytest.raises(SeekApiError):
        _client([httpx.Response(404, json={})] * 2, sent).get("/sample_types/19")

    assert len(sent) == 1


def test_a_delete_forbidden_while_authorization_lags_is_sent_again() -> None:
    """Seen 2026-12-29: a live test's teardown was refused its own fresh Sample (#889)."""
    sent: list[httpx.Request] = []
    client = _client([FORBIDDEN, httpx.Response(200, json={"status": "ok"})], sent)

    client.delete("/samples/2")

    assert [r.method for r in sent] == ["DELETE", "DELETE"]


def test_a_delete_of_a_missing_record_is_reported_at_once() -> None:
    sent: list[httpx.Request] = []

    with pytest.raises(SeekApiError) as raised:
        _client([httpx.Response(404, json={})] * 2, sent).delete("/samples/2")

    assert raised.value.status_code == 404
    assert len(sent) == 1
