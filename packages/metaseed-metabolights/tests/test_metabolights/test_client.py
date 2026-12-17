"""Tests for the MetaboLights web service client.

The request shape and JSON parsing are checked hermetically with a mock
transport. A live smoke test against the real MetaboLights API is marked
``network`` and skipped by the default test run.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from metaseed.metabolights.client import MetaboLightsClient

FIXTURE = Path(__file__).parent / "fixtures" / "study.json"


def test_study_builds_the_request_and_parses_the_document():
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["user_agent"] = request.headers.get("user-agent", "")
        return httpx.Response(200, json=json.loads(FIXTURE.read_text()))

    client = MetaboLightsClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    document = client.study("MTBLS1")

    assert captured["url"].endswith("/studies/MTBLS1")
    assert "metaseed" in captured["user_agent"]  # EBI etiquette
    assert document["isaInvestigation"]["identifier"] == "MTBLS1"


def test_study_unwraps_a_content_envelope():
    payload = {"content": {"isaInvestigation": {"identifier": "MTBLS9"}}}
    client = MetaboLightsClient(
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=payload))
        )
    )
    assert client.study("MTBLS9") == payload["content"]


def test_study_returns_empty_dict_for_non_object_payload():
    client = MetaboLightsClient(
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=[]))
        )
    )
    assert client.study("MTBLS0") == {}


def test_study_raises_on_http_error():
    client = MetaboLightsClient(
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(404))
        )
    )
    with pytest.raises(httpx.HTTPStatusError):
        client.study("MTBLS0")


_INDEX = '<a href="s_MTBLS0.txt">s_MTBLS0.txt</a> <a href="m_MTBLS0.tsv">m</a>'


def _download_server(
    answers: list, missing: set[str] = frozenset()
) -> tuple[MetaboLightsClient, list[str]]:
    """A client whose download server gives ``answers`` in turn, then the files.

    An answer is a status code or an exception class to raise; a file in
    ``missing`` is listed in the directory but answers 404.
    """
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path.rsplit("/", 1)[-1])
        if answers:
            answer = answers.pop(0)
            if isinstance(answer, int):
                return httpx.Response(answer)
            raise answer("boom", request=request)
        if asked[-1] in missing:
            return httpx.Response(404)
        if request.url.path.endswith("/"):
            return httpx.Response(200, text=_INDEX)
        return httpx.Response(200, text=f"text of {asked[-1]}")

    transport = httpx.MockTransport(handler)
    return MetaboLightsClient(http_client=httpx.Client(transport=transport)), asked


def test_a_dropped_connection_to_the_download_server_is_retried() -> None:
    """One failed request discarded every ISA-Tab file of the study (#808)."""
    client, asked = _download_server([httpx.ConnectError, 503])

    files = client.study_files("MTBLS0")

    assert files == {
        "m_MTBLS0.tsv": "text of m_MTBLS0.tsv",
        "s_MTBLS0.txt": "text of s_MTBLS0.txt",
    }
    assert asked[:3] == ["", "", ""]


def test_a_study_whose_directory_is_not_found_has_no_files() -> None:
    """A 404 on the download directory is the one answer meaning 'not public'."""
    client, asked = _download_server([404])

    assert client.study_files("MTBLS0") == {}
    assert asked == [""]


@pytest.mark.parametrize(
    "answers",
    [[503, 503, 503], [httpx.ReadTimeout] * 3, [403]],
    ids=["503", "timeout", "403"],
)
def test_a_download_server_that_keeps_failing_raises(answers: list) -> None:
    """Anything but a 404 on the directory is an error, not an embargo (#808)."""
    client, _asked = _download_server(answers)

    with pytest.raises(httpx.HTTPError):
        client.study_files("MTBLS0")


def test_a_listed_file_that_cannot_be_fetched_raises() -> None:
    """A file the directory lists but does not serve is not an embargo."""
    client, _asked = _download_server([], missing={"m_MTBLS0.tsv"})

    with pytest.raises(httpx.HTTPStatusError):
        client.study_files("MTBLS0")


@pytest.mark.network
def test_study_live_smoke():
    """Hit the real MetaboLights API (opt-in: ``-m network``)."""
    document = MetaboLightsClient().study("MTBLS1")
    assert isinstance(document, dict)
    investigation = document.get("isaInvestigation")
    if investigation:
        assert investigation.get("identifier") == "MTBLS1"
        assert isinstance(investigation.get("studies"), list)


@pytest.mark.network
@pytest.mark.parametrize("accession", ["MTBLS1", "MTBLS8183"])
def test_a_public_study_imports_into_a_valid_dataset(accession):
    """What MetaboLights serves for a public study must pass the metabolights
    profile. The one gap allowed is a contact's e-mail address, which the public
    web service withholds."""
    from metaseed.metabolights import import_accession

    issues = [
        (i.field, str(i.message)[:120])
        for i in import_accession(accession).validate().issues
        if i.field != "email"
    ]
    assert not issues, issues


@pytest.mark.network
def test_an_assay_the_web_service_renames_keeps_its_samples():
    """MTBLS366's ISA-JSON names its assay files differently from the files the
    study holds; the import must still read each assay's samples."""
    from metaseed.metabolights import import_accession

    issues = [
        (i.field, str(i.message)[:120])
        for i in import_accession("MTBLS366").validate().issues
        if i.field != "email"
    ]
    assert not issues, issues
