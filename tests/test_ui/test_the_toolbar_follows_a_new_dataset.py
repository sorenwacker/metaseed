"""A dataset made with New Dataset gets its toolbar once its first record exists (#505).

New Dataset opens the first record's form without a page load, so the page
was drawn with no dataset open and had no toolbar: Validate, Graph and Export
Excel stayed missing until a reload. The page now holds a slot that loads the
toolbar on the first ``entityCreated`` event and replaces itself with it
(docs/architecture/ui-helpers.md, *Dataset toolbar*). The browser half is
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
    assert 'hx-trigger="entityCreated from:body"' in slot
    assert 'hx-swap="outerHTML"' in slot


def test_a_page_with_its_toolbar_holds_no_slot() -> None:
    """A drawn toolbar is never replaced, so its view switches keep their state."""
    client = TestClient(create_app(AppState()), follow_redirects=True)
    page = client.post("/load-example/ena/1.0").text
    assert 'data-testid="dataset-bar"' in page
    assert _slot(page) is None


def test_the_route_draws_the_open_dataset_s_toolbar() -> None:
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.post("/load-example/ena/1.0")
    response = client.get("/dataset-bar")
    assert response.status_code == 200
    assert 'data-testid="dataset-bar"' in response.text
    assert 'data-testid="btn-export"' in response.text
    assert 'data-testid="btn-export-ena"' in response.text


def test_the_route_draws_nothing_without_an_open_dataset() -> None:
    """204: htmx leaves the slot in place for the next record."""
    response = TestClient(create_app(AppState())).get("/dataset-bar")
    assert response.status_code == 204
    assert response.text == ""
