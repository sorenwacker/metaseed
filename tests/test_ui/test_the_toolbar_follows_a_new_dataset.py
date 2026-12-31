"""A dataset made with New Dataset gets its toolbar once its first record exists (#505).

New Dataset opens the first record's form without a page load, so the page
was drawn with no dataset open and had no toolbar: Validate, Graph and Export
Excel stayed missing until a reload. The page now holds a slot that loads the
toolbar on ``datasetOpened`` or the first ``entityCreated`` event and replaces
itself with it (docs/architecture/ui-helpers.md, *Dataset toolbar*). The browser half is
``tests/test_ui/test_selenium.py::TestExcelExport``.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _slot(html: str) -> str | None:
    match = re.search(r'<div id="dataset-bar-slot"[^>]*>', html)
    return match.group(0) if match else None


def test_a_page_without_an_open_dataset_holds_the_slot() -> None:
    client = TestClient(create_app(AppState()))
    slot = _slot(client.get("/").text)
    assert slot is not None
    assert 'hx-get="/dataset-bar"' in slot
    assert 'hx-trigger="datasetOpened from:body, entityCreated from:body"' in slot
    assert 'hx-swap="outerHTML"' in slot


def test_a_page_with_its_toolbar_holds_no_slot() -> None:
    client = TestClient(create_app(AppState()), follow_redirects=True)
    page = client.post("/load-example/ena/1.0").text
    assert 'data-testid="dataset-bar"' in page
    assert _slot(page) is None


def test_a_drawn_toolbar_is_redrawn_only_for_another_dataset() -> None:
    """A record added keeps the toolbar, so its view switches keep their state.

    Another dataset opened without a page load (**Create dataset**) redraws
    it: the bar of the dataset open before stayed above the new one's form.
    """
    client = TestClient(create_app(AppState()), follow_redirects=True)
    page = client.post("/load-example/ena/1.0").text
    bar = re.search(r'<div[^>]*data-testid="dataset-bar"[^>]*>', page)
    assert bar is not None
    assert 'hx-trigger="datasetOpened from:body"' in bar.group(0)


def test_the_route_draws_the_open_dataset_s_toolbar() -> None:
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.post("/load-example/ena/1.0")
    response = client.get("/dataset-bar")
    assert response.status_code == 200
    assert 'data-testid="dataset-bar"' in response.text
    assert 'data-testid="btn-export"' in response.text
    assert 'data-testid="btn-export-ena"' in response.text


def test_a_new_dataset_without_a_record_gets_its_title_and_the_slot() -> None:
    """Nothing to validate or export yet, so no toolbar; but the window and the
    bar of the dataset open before must stop naming that one (261231)."""
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.post("/load-example/ena/1.0")
    client.post(
        "/new-dataset",
        data={"profile": "ena", "version": "1.0", "dataset": "test-new-and-empty"},
    )

    answer = client.get("/dataset-bar").text

    title = re.search(r"<title>(.*?)</title>", answer, flags=re.DOTALL)
    assert title is not None
    assert " ".join(title.group(1).split()) == "test-new-and-empty - Metaseed"
    assert _slot(answer) is not None
    assert 'data-testid="dataset-bar"' not in answer


def test_the_route_draws_nothing_without_an_open_dataset() -> None:
    """204: htmx leaves the slot in place for the next record."""
    response = TestClient(create_app(AppState())).get("/dataset-bar")
    assert response.status_code == 204
    assert response.text == ""
