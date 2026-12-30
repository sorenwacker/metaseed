"""Every page names itself in its title, and the navigation marks its section.

Every page drawn from ``base.html`` was titled *Metaseed*, so several open tabs
could not be told apart, and the Plugins page marked *Datasets* in the
navigation. See docs/architecture/ui-helpers.md, *Page titles*.
"""

from __future__ import annotations

import html
import re

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _title(page: str) -> str:
    match = re.search(r"<title>(.*?)</title>", page, re.DOTALL)
    assert match, "the page has no title"
    return html.unescape(" ".join(match.group(1).split()))


def _marked_sections(page: str) -> list[str]:
    return re.findall(r'class="nav-btn active" data-testid="nav-([\w-]+)"', page)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(AppState()), follow_redirects=True)


@pytest.fixture
def open_dataset(client: TestClient) -> str:
    """The example dataset, opened by loading it."""
    client.post("/load-example/miappe/1.2")
    page = client.get("/").text
    name = re.search(r'href="/dataset/([^"/]+)/edit"', page)
    assert name, "loading the example opened no dataset"
    return name.group(1)


def test_each_page_names_itself_and_marks_its_section(
    client: TestClient, open_dataset: str
) -> None:
    pages = {
        "/": ("Datasets - Metaseed", ["datasets"]),
        f"/dataset/{open_dataset}/edit": (f"{open_dataset} - Metaseed", ["datasets"]),
        "/graph": (f"Graph of {open_dataset} - Metaseed", ["datasets"]),
        "/settings": ("Plugins - Metaseed", ["plugins"]),
        "/spec-builder": ("Builder - Metaseed", ["spec-builder"]),
        "/explore/": ("Profile Comparison - Metaseed", ["explorer"]),
    }
    seen = {}
    for path, (title, sections) in pages.items():
        page = client.get(path).text
        assert _title(page) == title, path
        assert _marked_sections(page) == sections, path
        seen[_title(page)] = path

    assert len(seen) == len(pages), "two pages share a title"
