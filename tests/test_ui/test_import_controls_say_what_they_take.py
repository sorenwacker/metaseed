"""The import controls say what they take (261231).

Walking a pull from ENA, a reader pressed the Datasets page's **Import**, which
opens a file chooser; the repository pull is under **+ New Dataset**, *From a
repository*, and the empty Datasets page sent the reader to **Plugins** for it.
The toolbar's **Import** replaces the open dataset's records and did not say so.
See docs/specification/system-specification.md, *Pages in the web interface*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _file_button(page: str) -> str:
    found = re.search(r'<label class="btn[^"]*btn-file"[^>]*>\s*([^<]*?)\s*<', page)
    assert found, "no file button on the page"
    return found.group(0) + found.group(1)


def test_the_datasets_page_names_its_file_import_and_the_repository_pull() -> None:
    client = TestClient(create_app(AppState()))
    page = client.get("/").text

    button = _file_button(page)
    assert button.endswith("Import file"), button
    assert "as a new dataset" in button
    assert "From a repository" in page


def test_the_toolbar_import_says_it_replaces_the_records() -> None:
    client = TestClient(create_app(AppState()), follow_redirects=True)
    page = client.post("/load-example/ena/1.0").text
    bar = page[page.index('data-testid="dataset-bar"') :]

    button = _file_button(bar)
    assert button.endswith("Import file"), button
    assert "Replace this dataset's records" in button
