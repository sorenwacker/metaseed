"""The UI reads references and identifiers from the engine's helper.

Finding 42: the reference lookup took an entity's identifier from the first of
``unique_id``, ``identifier``, ``name``, ``title``, so a Darwin Core Occurrence
(keyed on ``occurrenceID``) was collected with an empty value and the lookup
offered none.

Finding 44: ``get_reference_fields`` parsed references itself, from the profile
loaded again from disk by name; for an open profile the loader cannot find, it
returned nothing, and every reference column went unhidden and unfilled.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.facade import ProfileFacade
from metaseed.session.state import AppState
from metaseed.specs.loader import SpecLoader
from metaseed.ui.app import create_app


def _lookup(state: AppState, entity_type: str) -> list[dict]:
    client = TestClient(create_app(state))
    return client.get(f"/api/lookup/{entity_type}").json()["results"]


def test_the_lookup_offers_an_entity_keyed_otherwise() -> None:
    state = AppState(profile="darwin-core", version="1.0")
    state.get_or_create_facade().add_entity(
        "Occurrence",
        {"occurrenceID": "urn:occ:1", "basisOfRecord": "HumanObservation"},
    )

    assert [r["value"] for r in _lookup(state, "Occurrence")] == ["urn:occ:1"]


def test_the_lookup_offers_an_isa_assay_by_its_filename() -> None:
    state = AppState(profile="isa", version="1.0")
    facade = state.get_or_create_facade()
    facade.add_entity(
        "Assay", {"filename": "a_test.txt", "study_id": "S1"}, skip_validation=True
    )

    assert [r["value"] for r in _lookup(state, "Assay")] == ["a_test.txt"]


def test_references_come_from_the_open_profile_not_the_disk() -> None:
    """A profile open in the UI but stored by no loader still has references."""
    spec = (
        SpecLoader()
        .load_profile("1.2", "miappe")
        .model_copy(update={"name": "test-unsaved-profile"})
    )
    state = AppState(profile="test-unsaved-profile", version="1.2")
    state.facade = ProfileFacade("test-unsaved-profile", "1.2", spec=spec)
    client = TestClient(create_app(state))

    refs = client.get("/api/reference-fields/Study").json()

    assert refs["investigation_id"] == {
        "target_entity": "Investigation",
        "target_field": "unique_id",
    }


def test_the_ui_resolves_no_reference_or_identifier_itself() -> None:
    """No profile reload in the UI helpers, and no list of usual identifier names."""
    helpers = (
        Path(__file__).resolve().parents[2] / "src" / "metaseed" / "ui" / "helpers"
    )
    offenders = [
        path.name
        for path in sorted(helpers.glob("*.py"))
        if "SpecLoader(" in path.read_text()
        or '"unique_id", "identifier"' in path.read_text()
    ]
    assert offenders == []
