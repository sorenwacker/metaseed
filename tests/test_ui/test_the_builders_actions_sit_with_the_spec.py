"""What acts on a spec sits with the spec, not in the shared header.

The builder put Sidebar, Layout, Preview, Export, Save and New Spec in the
header every page shares, beside the global navigation. They act on one spec
and nothing else, while the row directly below -- "13 entities" and the zoom
controls -- is the spec's own toolbar and had room.

The navigation gate (test_one_navigation.py) guards the links and the bar
itself; this guards where a page's own actions go.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


def _page() -> str:
    """The builder page metaseed serves for a new spec: its header and the
    editor frame, as they reach the browser."""
    response = TestClient(create_app(AppState())).post("/spec-builder/new")
    assert response.status_code == 200
    return response.text


#: Every control that acts on the open spec.
ACTIONS = ("toggleSidebar()", "autoLayout()", "showPreview()", "saveSpec()")


def _toolbar(text: str) -> str:
    start = text.index('class="erd-canvas-toolbar"')
    return text[start : text.index("erd-canvas-wrapper", start)]


def _header_block(text: str) -> str:
    start = text.index("<header")
    return text[start : text.index("</header>", start)]


def test_the_actions_are_in_the_canvas_toolbar() -> None:
    toolbar = _toolbar(_page())

    for action in ACTIONS:
        assert action in toolbar, f"{action} is not with the spec it acts on"
    assert "New Spec" in toolbar
    assert 'href="/spec-builder/export"' in toolbar


def test_the_shared_header_carries_none_of_them() -> None:
    header = _header_block(_page())

    for action in ACTIONS:
        assert action not in header, f"{action} is back in the header every page shares"
    assert "btn-header" not in header


def test_the_entity_count_still_leads_the_toolbar() -> None:
    """The count says what is on the canvas; the actions follow it."""
    toolbar = _toolbar(_page())

    assert toolbar.index("canvas-info") < toolbar.index("spec-actions")
    assert "entities" in toolbar
