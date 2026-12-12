"""A SEEK refusal says what was sent (#645).

The SEEK live suite failed a different test in some serial runs, with SEEK
refusing a sample ("includes a new private sample"). Each passes alone, so
the refusal cannot be repeated on demand; the failure itself has to carry the
request SEEK refused.
"""

from __future__ import annotations

import json

import httpx
import pytest

from metaseed.seek import SeekClient
from metaseed.seek.client import SeekApiError

REFUSAL = {
    "errors": [
        {
            "source": {"pointer": "/data/relationships/linked_samples"},
            "detail": "includes a new private sample",
        }
    ]
}


def _client() -> SeekClient:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json=REFUSAL)

    transport = httpx.MockTransport(answer)
    return SeekClient("http://seek.test", http_client=httpx.Client(transport=transport))


def _refusal(description: str = "") -> SeekApiError:
    with pytest.raises(SeekApiError) as raised:
        _client().create_investigation(
            title="test-sample", project_id="1", description=description
        )
    return raised.value


def test_a_refusal_carries_the_request_body() -> None:
    refusal = _refusal()

    sent = json.loads(refusal.request_body)
    assert sent["data"]["attributes"]["title"] == "test-sample"
    assert any(
        "SEEK refused this request" in note and "test-sample" in note
        for note in getattr(refusal, "__notes__", [])
    )


def test_the_message_stays_one_line() -> None:
    refusal = _refusal()

    assert "test-sample" not in str(refusal)
    assert "includes a new private sample" in str(refusal)


def test_a_large_body_is_cut() -> None:
    assert len(_refusal("x" * 20000).request_body) <= 4000
