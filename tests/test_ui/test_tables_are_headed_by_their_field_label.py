"""A child table is headed by its field's label, as the form's fields are.

The form labels a field *Biological materials*; its table was headed
*Biological Materials*, the code name title-cased, and the full-page table's
breadcrumb showed ``biological_materials`` itself.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _open_study() -> tuple[TestClient, str]:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    study = next(n for n in state.nodes_by_id.values() if n.entity_type == "Study")
    return client, client.get(f"/form/Study/{study.id}").text


def test_the_inline_table_is_headed_by_the_label() -> None:
    _client, html = _open_study()

    section = html.split('data-testid="inline-table-biological_materials"')[1]
    heading = re.search(r"<h4>\s*([^<]+?)\s*<", section)
    assert heading and heading.group(1) == "Biological materials"


def test_the_full_page_table_and_its_breadcrumb_use_the_label() -> None:
    client, _ = _open_study()

    html = client.get("/table/Study/biological_materials").text

    title = re.search(r'<h2 class="card-title"[^>]*>\s*([^<]+?)\s*<', html)
    assert title and title.group(1) == "Biological materials"
    assert '<span class="breadcrumb-item active">Biological materials</span>' in html
