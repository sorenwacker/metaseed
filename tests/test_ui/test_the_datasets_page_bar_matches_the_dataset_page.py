"""The Datasets page's dataset bar says what the dataset page's says (261229).

With a dataset open, the bar stays on the Datasets page; that page passed it
the name alone, and it read "- 0 root entities", without the standard, the
version or the profile's exports. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _bar(html: str) -> str:
    """The bar's text, tags and whitespace collapsed."""
    bar = re.search(
        r'data-testid="dataset-bar"[^>]*>(.*?)</div>\s*</div>', html, flags=re.DOTALL
    )
    assert bar is not None, "no dataset bar on the page"
    return " ".join(re.sub(r"<[^>]+>", " ", bar.group(1)).split())


def test_the_datasets_page_bar_reads_as_the_dataset_page_bar() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    dataset_page = client.post("/load-example/miappe/1.2").text

    assert _bar(client.get("/").text) == _bar(dataset_page)
