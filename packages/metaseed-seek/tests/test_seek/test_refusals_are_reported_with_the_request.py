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


def _redirecting_client() -> SeekClient:
    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://seek.test/"})

    transport = httpx.MockTransport(answer)
    return SeekClient("http://seek.test", http_client=httpx.Client(transport=transport))


def test_a_redirect_is_a_refusal() -> None:
    """SEEK redirects a JSON request it refuses in a before-filter to ``/``.

    Seen 2026-12-12 on a Sample into a Sample Type whose authorization had not
    caught up; read as an empty document, it surfaced as ``KeyError: 'data'``.
    """
    with pytest.raises(SeekApiError) as raised:
        _redirecting_client().create_investigation(title="test-sample", project_id="1")

    assert raised.value.status_code == 302
    assert "redirected to http://seek.test/" in str(raised.value)


def test_a_redirect_on_a_read_is_a_refusal() -> None:
    with pytest.raises(SeekApiError):
        _redirecting_client().get("/samples/1")


# What SEEK's error_messages_for renders into a form it refuses, inside the
# whole page; seen 2026-12-12 from POST /isa_assays (422).
REFUSED_FORM = """<!doctype html>
<html lang="en"><head><title>SEEK</title>
<link rel="stylesheet" href="/assets/application.css" /></head>
<body><div id="error_explanation" class="error_explanation">
<h2>2 errors prohibited this isa assay from being saved</h2>
<p>There were problems with the following fields:</p>
<ul><li>[Assay]: Study must be selected and valid</li>
<li>[Sample type]: Should have exactly one attribute with the &#39;protocol&#39; ISA tag selected</li></ul>
</div><form action="/isa_assays"></form></body></html>"""


def test_a_refused_form_reports_seek_s_messages() -> None:
    response = httpx.Response(
        422,
        html=REFUSED_FORM,
        request=httpx.Request("POST", "http://seek.test/isa_assays"),
    )

    detail = SeekApiError(response).detail

    assert detail == (
        "[Assay]: Study must be selected and valid; [Sample type]: Should have "
        "exactly one attribute with the 'protocol' ISA tag selected"
    )
