"""A stored specification the current rules refuse can be opened and repaired (#540).

A rule added to the specification format applies to every specification saved
before it. Opening such a one in the Spec Builder answered a JSON 404, and a
dataset built on it answered 500, so nothing in the interface could fix it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from metaseed.paths import get_user_specs_dir
from metaseed.session.state import AppState
from metaseed.specs.loader import SpecLoader
from metaseed.ui.app import create_app

PROFILE = """\
name: test-broken
version: "1.0"
display_name: Test broken
description: A stored specification a newer rule refuses.
root_entity: Agent
entities:
  Agent:
    description: An agent.
    fields:
      - name: name
        type: string
        required: true
        description: Name.
        example: Ada
      - name: agent_type
        type: list
        description: Kinds.
        constraints:
          pattern: "^[a-z]+$"
"""
REPAIRED = PROFILE.replace(
    "        type: list\n", "        type: list\n        items: string\n"
)
STILL_REFUSED = PROFILE.replace("Kinds.", "The kinds.")


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    path = get_user_specs_dir() / "test-broken" / "1.0" / "profile.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(PROFILE)
    return path


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(AppState()))


def test_opening_a_refused_spec_shows_what_is_wrong(
    stored: Path, client: TestClient
) -> None:
    page = client.post("/spec-builder/clone/test-broken/1.0")

    assert page.status_code == 200
    assert 'data-testid="spec-repair"' in page.text
    assert "holds no item type" in page.text
    assert "pattern: &#34;^[a-z]+$&#34;" in page.text or '"^[a-z]+$"' in page.text
    assert 'action="/spec-builder/repair/test-broken/1.0"' in page.text


def test_a_corrected_text_is_stored_and_opens_in_the_editor(
    stored: Path, client: TestClient
) -> None:
    page = client.post(
        "/spec-builder/repair/test-broken/1.0", data={"spec_text": REPAIRED}
    )

    assert page.status_code == 200
    assert 'data-testid="spec-repair"' not in page.text
    assert 'data-testid="btn-tree-layout"' in page.text
    assert stored.read_text() == REPAIRED
    field = SpecLoader("test-broken").load_profile("1.0").entities["Agent"].fields[1]
    assert field.items == "string"


def test_a_text_that_still_fails_is_not_written(
    stored: Path, client: TestClient
) -> None:
    page = client.post(
        "/spec-builder/repair/test-broken/1.0", data={"spec_text": STILL_REFUSED}
    )

    assert page.status_code == 400
    assert "holds no item type" in page.text
    assert "The kinds." in page.text
    assert stored.read_text() == PROFILE


def test_only_the_user_s_own_specifications_are_repaired(
    stored: Path, client: TestClient
) -> None:
    shipped = SpecLoader("miappe").find_profile_file("1.2", "miappe")
    assert shipped is not None
    before = shipped.read_text()

    answer = client.post(
        "/spec-builder/repair/miappe/1.2", data={"spec_text": REPAIRED}
    )

    assert answer.status_code == 404
    assert shipped.read_text() == before


def test_a_dataset_on_a_refused_spec_names_the_problem_and_offers_the_repair(
    stored: Path, client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    datasets = tmp_path / "datasets"
    datasets.mkdir()
    monkeypatch.setenv("METASEED_DATASETS_DIR", str(datasets))
    (datasets / "test-on-broken.json").write_text(
        json.dumps(
            {
                "name": "test-on-broken",
                "profile": "test-broken",
                "version": "1.0",
                "entities": [{"_type": "Agent", "name": "Ada", "_node_id": "a1"}],
            }
        )
    )
    client = TestClient(create_app(AppState()))

    page = client.get("/dataset/test-on-broken/edit")

    assert page.status_code == 200
    assert 'data-testid="dataset-profile-refused"' in page.text
    assert "holds no item type" in page.text
    assert 'action="/spec-builder/clone/test-broken/1.0"' in page.text
