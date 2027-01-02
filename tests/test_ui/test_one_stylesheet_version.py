"""Every page names its stylesheet and scripts by content hash (261229).

The version query is what makes a browser fetch a changed file. The links
carried hand-kept numbers (``style.css?v=108``), and a gate checked only that
the templates agreed on one: a stylesheet change that left the number alone
stayed invisible in a browser that had the page cached. ``make stylesheet``
now writes each file's hash into its links, and this fails while one is stale.
The Spec Builder's frame links through ``{{ static_url }}/`` and kept hand-kept
numbers that neither the stamp nor this gate saw. See
docs/architecture/ui-helpers.md, *stylesheet*.
"""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.ui_assets import STATIC_DIR, TEMPLATES_DIR, part_hash, static_links


def test_every_static_link_in_a_template_carries_its_file_s_hash() -> None:
    stale = [
        f"{template.relative_to(TEMPLATES_DIR)}: {link}"
        for template in TEMPLATES_DIR.rglob("*.html")
        for path, link in static_links(template)
        if not link.endswith(f"{path}?h={part_hash(STATIC_DIR / path)}")
    ]
    assert stale == [], "run make stylesheet"


def test_a_page_links_the_stylesheet_by_the_hash_of_its_bytes() -> None:
    page = TestClient(create_app(AppState())).get("/").text
    digest = hashlib.sha256(
        (STATIC_DIR / "css" / "style.css").read_bytes()
    ).hexdigest()[:12]

    assert f"/static/css/style.css?h={digest}" in page
