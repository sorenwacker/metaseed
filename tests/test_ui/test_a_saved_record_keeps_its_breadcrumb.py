"""A record's breadcrumb stays the same after its Save (261231).

Walking the SEEK tutorial, the Assay's form opened with *Entities >
Investigation: Pot trial 2026 > studies > Study: Greenhouse pot trial > assays
> Assay: Leaf RNA-seq*, and after **Save** read *Entities > Assay: Leaf
RNA-seq*: the form drawn after a Save was built apart from the one drawn on
opening the record, and passed no breadcrumb. See
docs/specification/system-specification.md, *Saving rows in the web interface*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _breadcrumb(page: str) -> list[str]:
    nav = re.search(r'data-testid="breadcrumb">(.*?)</nav>', page, re.DOTALL)
    assert nav, "the form has no breadcrumb"
    items = re.findall(
        r'class="breadcrumb-item[^"]*">(.*?)</span>', nav.group(1), re.DOTALL
    )
    return [" ".join(re.sub(r"<[^>]+>", " ", i).split()) for i in items]


def test_save_draws_the_breadcrumb_the_form_opened_with() -> None:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    study = next(n for n in state.nodes_by_id.values() if n.entity_type == "Study")
    opened = client.get(f"/form/Study/{study.id}").text
    assert any(i.startswith("Investigation") for i in _breadcrumb(opened))

    saved = client.put(f"/entity/{study.id}", data=dict(study.data))

    assert "Saved Study" in saved.text, saved.text[:400]
    assert _breadcrumb(saved.text) == _breadcrumb(opened)
