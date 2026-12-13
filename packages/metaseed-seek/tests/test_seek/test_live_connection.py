"""The connection check against a real SEEK (#653).

SEEK answers a request with a key it does not know as an anonymous one and
still lists its public projects, so a check that only listed projects passed
for a mistyped key. Marked ``network``; set ``SEEK_URL`` and ``SEEK_API_KEY``
(``make seek-live`` does).
"""

from __future__ import annotations

import os

import pytest

from metaseed.seek.connection import check_connection

pytestmark = pytest.mark.network


def _url() -> str:
    url = os.environ.get("SEEK_URL")
    if not url:
        pytest.skip("set SEEK_URL to run the live tests")
    return url


def test_a_made_up_key_fails_against_a_real_seek() -> None:
    result = check_connection({"url": _url(), "api_key": "test-not-a-real-token"})

    assert not result.ok, result.message
    assert "not recognise" in result.message


def test_the_real_key_names_its_account() -> None:
    url, token = _url(), os.environ.get("SEEK_API_KEY")
    if not token:
        pytest.skip("set SEEK_API_KEY to check a real key")

    result = check_connection({"url": url, "api_key": token})

    assert result.ok, result.message
    assert "as " in result.message and result.projects
