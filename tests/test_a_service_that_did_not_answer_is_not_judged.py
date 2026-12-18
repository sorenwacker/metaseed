"""A rate-limited service did not answer; it did not judge anything (#708).

The retry loop in ``metaseed.http_retry`` treats ``429`` as transient, but the
importer outcome and the hub, SEEK and ENA connection checks each decided
"did the service answer?" themselves and counted only ``5xx``. A rate-limited
repository therefore reported the user's accession as failed and the user's
credentials as refused. One rule, ``metaseed.availability``, now decides.
"""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from tests.test_ui.test_import_from_new_dataset import IMPORTER, _post, _saved

ROOT = Path(__file__).resolve().parents[1]
RULE = ROOT / "src" / "metaseed" / "availability.py"


def _rate_limited(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(429, text="Too Many Requests")


def test_a_rate_limited_import_is_not_checked(temp_datasets_dir) -> None:
    def _throttled(_accession: str, **_kwargs: object):
        request = httpx.Request("GET", "https://repository.example.org/record")
        response = httpx.Response(429, request=request)
        raise httpx.HTTPStatusError("429", request=request, response=response)

    client = TestClient(create_app(AppState()))
    with patch(IMPORTER, _throttled):
        response = _post(client, "PXD000001")

    assert 'data-status="not_checked"' in response.text, response.text
    assert _saved() == []


def test_a_rate_limited_webin_does_not_judge_the_credentials() -> None:
    from metaseed.ena.connection import check_connection

    result = check_connection(
        {"webin_username": "Webin-12345", "webin_password": "test-secret"},
        http_client=httpx.Client(transport=httpx.MockTransport(_rate_limited)),
    )

    assert not result.ok
    assert "were not judged" in result.message, result.message


def test_a_rate_limited_seek_is_not_said_to_refuse() -> None:
    from metaseed.seek.connection import check_connection

    result = check_connection(
        {"url": "http://seek.test"},
        http_client=httpx.Client(transport=httpx.MockTransport(_rate_limited)),
    )

    assert not result.ok
    assert "not serving SEEK right now" in result.message, result.message


def test_a_rate_limited_hub_is_not_said_to_refuse() -> None:
    from metaseed.hub.connection import check_connection

    result = check_connection(
        {"url": "https://hub.test", "token": "opaque"},
        http_client=httpx.Client(transport=httpx.MockTransport(_rate_limited)),
    )

    assert not result.ok
    assert "not serving the hub right now" in result.message, result.message


def test_only_the_rule_decides_whether_a_service_answered() -> None:
    """A status compared with 500 outside the rule is a second rule."""
    roots = [ROOT / "src" / "metaseed", *ROOT.glob("packages/*/src")]
    pattern = re.compile(r">=\s*(500|HTTPStatus\.INTERNAL_SERVER_ERROR)\b")
    offenders = [
        str(path.relative_to(ROOT))
        for root in roots
        for path in sorted(root.rglob("*.py"))
        if path != RULE and pattern.search(path.read_text(encoding="utf-8"))
    ]

    assert not offenders, (
        "these decide for themselves whether a service answered; use "
        "metaseed.availability.service_did_not_answer:\n  " + "\n  ".join(offenders)
    )
