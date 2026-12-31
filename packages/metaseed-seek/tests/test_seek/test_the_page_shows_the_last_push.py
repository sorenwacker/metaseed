"""The SEEK page shows the latest push, running or finished (261230).

A push that a check refused finished before its response was drawn, and the
page showed nothing; a push that finished while the page was closed was not
shown on return either. See docs/guides/seek-export.md, *Sync the dataset to
SEEK*.
"""

from __future__ import annotations

import threading

import pytest
from fastapi.testclient import TestClient

from metaseed.seek.sync import SyncResult
from metaseed.seek.ui.routes import SeekSyncJob
from metaseed.session.state import AppState
from metaseed.settings import Settings
from metaseed.ui.app import create_app


@pytest.fixture
def page(tmp_path):
    state = AppState(profile="isa", version="1.0")
    app = create_app(state)
    settings = Settings(tmp_path / "settings.json")
    app.state.settings = settings
    return TestClient(app), state, settings


def _finished(result: SyncResult | None = None, error: str | None = None):
    job = SeekSyncJob(dataset_name="test-push", seek_url="http://seek.test")
    job.result, job.error, job.done = result, error, True
    return job


def _pushed() -> SyncResult:
    result = SyncResult()
    result.investigations = {"n1": "7"}
    result.created = [("investigation", "7")]
    return result


def test_a_finished_push_shows_its_result_on_the_page(page) -> None:
    client, state, _settings = page
    state.seek_sync = _finished(_pushed())

    html = client.get("/seek").text

    assert 'data-testid="seek-sync-result"' in html
    assert "Created 1 resource in SEEK" in html


def test_a_push_that_failed_shows_its_error_on_the_page(page) -> None:
    client, state, _settings = page
    state.seek_sync = _finished(error="Sync failed: SEEK answered 502")

    html = client.get("/seek").text

    assert 'data-testid="seek-sync-error"' in html
    assert "Sync failed: SEEK answered 502" in html


def test_a_refused_push_says_nothing_was_sent(page) -> None:
    client, state, _settings = page
    result = SyncResult(refused=True)
    result.errors = [
        (
            "template:source",
            "no ISA Template titled 'p study source (1.0)' on this SEEK",
        ),
        (
            "template:sample",
            "no ISA Template titled 'p study sample (1.0)' on this SEEK",
        ),
    ]
    state.seek_sync = _finished(result)

    html = client.get("/seek").text
    block = html.split('data-testid="seek-sync-refused"')[1].split("</div>")[0]

    assert "Nothing was sent to SEEK" in block
    assert (
        "<li>no ISA Template titled &#39;p study sample (1.0)&#39; on this SEEK</li>"
        in block
    )
    assert "incomplete" not in html


def test_the_result_names_the_dataset_and_links_its_investigation(page) -> None:
    client, state, _settings = page
    state.seek_sync = _finished(_pushed())

    block = client.get("/seek").text.split('data-testid="seek-sync-result"')[1]

    assert "test-push" in block.split("</strong>")[0]
    assert 'href="http://seek.test/investigations/7"' in block


def test_pressing_sync_brings_you_back_to_the_page(page, monkeypatch) -> None:
    # A reload of the response to the form's POST asked to send it again,
    # which started a second push.
    import metaseed.seek.sync as sync_module

    client, state, settings = page
    settings.set_adapter_config("seek", {"url": "http://seek.test", "api_key": "k"})
    client.post("/entity", data={"_entity_type": "Investigation", "identifier": "I"})

    class _Seek:
        def default_project_id(self) -> str:
            return "1"

    monkeypatch.setattr("metaseed.seek.client_from_settings", lambda _c: _Seek())
    monkeypatch.setattr("metaseed.seek.provision.resolve_cv_ids", lambda *_a, **_k: {})
    finished = threading.Event()

    def fake_sync(*_args, **_kwargs) -> SyncResult:
        finished.set()
        return _pushed()

    monkeypatch.setattr(sync_module, "sync_dataset_to_seek", fake_sync)

    response = client.post(
        "/seek/sync", data={"project_id": "1"}, follow_redirects=False
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/seek"
    assert finished.wait(timeout=5)
    assert state.seek_sync.seek_url == "http://seek.test"


def test_the_kinds_listed_add_up_to_the_records_created(page) -> None:
    """Walking the SEEK tutorial, 11 created were listed as 9 (261231).

    The push of a Study with one Assay created an assay stream and a placeholder
    Sample Type beside the dataset's records; the result counted them and did
    not list them.
    """
    client, state, _settings = page
    result = SyncResult()
    result.investigations = {"inv": "17"}
    result.studies = {"study": "18"}
    result.assays = {"assay": "31"}
    result.samples = {f"s{i}": str(100 + i) for i in range(6)}
    result.assay_streams = {"18": "30"}
    result.created = [
        ("investigation", "17"),
        ("sample_type", "62"),
        ("isa_study", "18"),
        ("isa_assay", "30"),
        ("isa_assay", "31"),
        *[("sample", str(100 + i)) for i in range(6)],
    ]
    state.seek_sync = _finished(result)

    html = " ".join(client.get("/seek").text.split())

    assert "Created 11 resources in SEEK" in html
    assert "SEEK also needed 1 assay stream and 1 Sample Type." in html


def test_records_whose_input_was_not_uploaded_are_counted_and_named(page) -> None:
    """Walking the SEEK tutorial, 6 records missed SEEK and the page named 2 (261231).

    After an upgrade the plants' new values differed from SEEK's, so the plants
    were not sent; the leaves and RNA naming them as input were not created
    either, and the page said only that 2 entities were not uploaded.
    """
    client, state, _settings = page
    result = SyncResult()
    result.investigations = {"inv": "19"}
    result.reused = {"inv": "19"}
    result.skipped = [
        ("plant-01", "Source 'plant-01' has the title of a sample already on SEEK")
    ]
    result.unlinked = [
        (
            "leaf-01",
            "Sample names 'plant-01' as its input, but no sample with that title "
            "was placed in the preceding level",
        ),
    ]
    state.seek_sync = _finished(result)

    html = " ".join(client.get("/seek").text.split())

    assert "but 2 entities were not uploaded" in html
    assert (
        "Not created: Sample names &#39;plant-01&#39; as its input, but no sample "
        "with that title was placed in the preceding level"
    ) in html


def test_a_created_record_nothing_reaches_is_named(page) -> None:
    client, state, _settings = page
    result = _pushed()
    result.samples = {"s1": "40"}
    result.created.append(("sample", "40"))
    result.unlinked = [
        ("s1", "Sample was created, but its material chain reaches no Assay")
    ]
    state.seek_sync = _finished(result)

    html = " ".join(client.get("/seek").text.split())

    assert "Created 2 resources in SEEK." in html
    assert (
        "Unlinked: Sample was created, but its material chain reaches no Assay" in html
    )
