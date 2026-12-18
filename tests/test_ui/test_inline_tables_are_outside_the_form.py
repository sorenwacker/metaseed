"""Inline tables are rendered outside the entity form (#604).

Inside the form, a row's inputs share names with the form's own fields and
with the other rows: a cell's POST carried the whole form and stored the last
row's values in the edited row, and saving the form stored the last row's values
in the parent. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _inside_and_after_the_form(html: str) -> tuple[str, str]:
    """The entity form's markup and what follows it."""
    start = html.index('data-testid="form-entity"')
    end = html.index("</form>", start)
    return html[start:end], html[end:]


def _client_on_the_investigation() -> tuple[TestClient, str]:
    state = AppState()
    client = TestClient(create_app(state), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    root = next(n for n in state.nodes_by_id.values() if not n.parent_id)
    return client, client.get(f"/form/{root.entity_type}/{root.id}").text


def test_the_entity_forms_inline_tables_follow_the_form() -> None:
    _, html = _client_on_the_investigation()

    inside, after = _inside_and_after_the_form(html)

    assert 'data-testid="inline-table-studies"' in after
    assert not re.search(r'data-testid="inline-(cell|table)-', inside)


def test_the_nested_forms_inline_tables_follow_the_form() -> None:
    client, _ = _client_on_the_investigation()

    html = client.get("/nested/Investigation/studies/0").text
    inside, after = _inside_and_after_the_form(html)

    assert 'data-testid="inline-table-' in after
    assert not re.search(r'data-testid="inline-(cell|table)-', inside)
