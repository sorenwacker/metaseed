"""SEEK calls catch SEEK's failures, and let a bug through (#620)."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from metaseed.seek.client import SeekApiError
from metaseed.seek.connection import check_connection
from metaseed.seek.context import SyncResult
from metaseed.seek.sync import _create_study_data_file

_SEEK = {"url": "https://seek.test", "api_key": "test-key"}


def _client(handler: Any) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_a_seek_that_answers_with_a_page_is_diagnosed() -> None:
    check = check_connection(
        _SEEK, http_client=_client(lambda _r: httpx.Response(200, text="<html/>"))
    )

    assert check.ok is False


def test_a_bug_while_checking_seek_is_raised() -> None:
    def broken(_request: httpx.Request) -> httpx.Response:
        raise TypeError("a bug")

    with pytest.raises(TypeError):
        check_connection(_SEEK, http_client=_client(broken))


class _Writer:
    def __init__(self, failure: Exception) -> None:
        self._failure = failure

    def find_data_file_id_by_title(self, _title: str, project_id: str) -> None:
        return None

    def create_data_file(self, **_kwargs: Any) -> str:
        raise self._failure


def _refusal(detail: str) -> httpx.Response:
    return httpx.Response(
        422,
        json={"errors": [{"detail": detail}]},
        request=httpx.Request("POST", "https://seek.test/data_files"),
    )


_FILES = [("test-a.csv", "https://data.example.org/test/a.csv")]


def test_seek_refusing_a_study_s_files_is_an_error_in_the_result() -> None:
    result = SyncResult()

    _create_study_data_file(
        _Writer(SeekApiError(_refusal("unreachable URL"))),
        "1",
        "2",
        "n1",
        _FILES,
        result,
    )

    assert result.errors and "unreachable URL" in result.errors[0][1]


def test_a_bug_registering_a_study_s_files_is_raised() -> None:
    with pytest.raises(TypeError):
        _create_study_data_file(
            _Writer(TypeError("a bug")), "1", "2", "n1", _FILES, SyncResult()
        )
