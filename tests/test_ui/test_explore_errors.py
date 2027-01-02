"""Bad user input to the explore routes is a 400, not a 500.

The three explore handlers mapped ValueError (user-selected profiles) to 500
while the sibling /api/merge maps it to 400, and a submitted spec without a
"/" was silently dropped, so a fully malformed selection reached compare([])
and surfaced as a 500 with a misleading message.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(AppState()))


def test_a_spec_without_a_slash_is_rejected_not_dropped(client) -> None:
    response = client.post("/explore/compare", data={"profiles": ["miappe"]})
    assert response.status_code == 400
    assert "miappe" in response.json()["error"]


def test_an_unknown_profile_is_the_callers_mistake(client) -> None:
    response = client.post(
        "/explore/compare", data={"profiles": ["nope/1.0", "miappe/1.1"]}
    )
    assert response.status_code == 400


def test_graph_route_maps_bad_input_to_400(client) -> None:
    response = client.get("/explore/graph/nope")
    assert response.status_code == 400


def test_report_route_maps_bad_input_to_400(client) -> None:
    response = client.get("/explore/report/markdown/nope")
    assert response.status_code == 400


def test_a_report_of_one_unknown_profile_version_is_the_callers_mistake(client) -> None:
    response = client.get("/explore/report/markdown/miappe/9.9")
    assert response.status_code == 400
    assert "miappe version 9.9" in response.text


def test_the_explorer_page_has_a_place_for_validation_rules_and_the_graph_carries_them():
    # "The explorers don't show all details and rules": the page now renders a
    # sidebar rules section, and the graph data it fetches carries each
    # profile's rules and each field's details for the entity panel.
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.ui.app import create_app

    client = TestClient(create_app(AppState()))
    page = client.get("/explore/").text
    assert 'data-testid="explore-rules"' in page
    assert 'data-testid="explore-profile"' in page
    # The panel lives in one script metaseed serves, so the hub's explorer
    # renders the same panel rather than its own lesser copy.
    assert "/static/js/explore-panel.js" in page
    assert "function selectEntity" not in page, "the page must not carry its own panel"
    script = client.get("/static/js/explore-panel.js")
    assert script.status_code == 200
    for name in ("renderEntityPanel", "renderRules", "renderProfileMeta", "renderSeek"):
        assert f"function {name}" in script.text
    graph = client.get("/explore/graph/isa/1.0").json()
    assert "rules" in graph and "profiles_meta" in graph
    node = next(n for n in graph["nodes"] if n["data"].get("name") == "Investigation")
    assert "rules" in node["data"]
    assert all("details" in f for f in node["data"]["fields"])


def test_a_bad_profile_name_in_a_report_request_comes_back_as_text_not_markup():
    # The 400 quotes what the caller sent. As HTML that was a reflected script;
    # as text the browser shows it and runs nothing.
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.ui.app import create_app

    client = TestClient(create_app(AppState()))
    response = client.get("/explore/report/markdown/<img src=x onerror=alert(1)>")
    assert response.status_code == 400
    assert response.headers["content-type"].startswith("text/plain")
    assert "onerror" in response.text, "the caller still sees what was refused"


def test_a_profile_pick_and_a_page_label_do_not_build_markup_from_values():
    # The profile key goes into innerHTML, encoded on the way, and this keeps
    # it so. (core.js no longer builds a /profile/ URL from a select: no page
    # rendered that select, and the switch is posted since #656.)
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "src" / "metaseed" / "ui"
    core = (root / "static" / "js" / "core.js").read_text()
    assert "'/profile/'" not in core
    explore = (root / "templates" / "explore" / "index.html").read_text()
    assert "${escapeHtml(profileName(profiles[0]))}" in explore
    assert "${profiles[0]}" not in explore
