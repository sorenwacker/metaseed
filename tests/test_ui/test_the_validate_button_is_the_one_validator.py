"""The Validate button reports what the one validator reports.

``GET /api/validate`` -- the dataset toolbar's Validate button -- ran a loop of
its own: ``validate_entity`` per node, by profile name. A reference to a
record that does not exist went unreported there while ``check`` and
``validate()`` reported it, and a facade built from a supplied spec had every
entity reported as an unknown type (#636). See
docs/specification/system-specification.md, "There is one validator".
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from metaseed import MetaseedClient
from metaseed.facade import ProfileFacade
from metaseed.specs.loader import SpecLoader
from metaseed.ui.app import create_app
from metaseed.ui.state import AppState


def _validate(facade: ProfileFacade, build: Any) -> dict[str, Any]:
    """``GET /api/validate`` over the dataset ``build`` adds to ``facade``."""
    state = AppState()
    state.profile, state.version = facade.profile, facade.version
    state.facade = facade
    build(state)
    client = TestClient(create_app(state), base_url="http://127.0.0.1")
    response = client.get("/api/validate")
    assert response.status_code == 200, response.text
    return response.json()


def _investigation_with_a_dangling_reference(state: AppState) -> None:
    inv = state.add_node(
        "Investigation", {"unique_id": "INV-1", "title": "T"}, skip_validation=True
    )
    study = state.add_node(
        "Study",
        {"unique_id": "STU-1", "title": "S"},
        parent_id=inv.id,
        skip_validation=True,
    )
    state.add_node(
        "ObservationUnit",
        {"unique_id": "OU-1", "study_id": "STU-9"},
        parent_id=study.id,
        skip_validation=True,
    )


def _messages(report: dict[str, Any]) -> dict[str, list[str]]:
    return {
        entry["entity_type"]: sorted(e["message"] for e in entry["errors"])
        for entry in report["results"]
    }


def test_a_reference_to_a_record_that_does_not_exist_is_reported() -> None:
    report = _validate(
        ProfileFacade("miappe", "1.2"), _investigation_with_a_dangling_reference
    )

    unit = _messages(report)["ObservationUnit"]
    assert any("STU-9" in message for message in unit), unit


def test_the_button_reports_what_validate_reports() -> None:
    facade = ProfileFacade("miappe", "1.2")
    report = _validate(facade, _investigation_with_a_dangling_reference)

    issues = MetaseedClient.from_facade(facade).validate().issues
    by_entity: dict[str, list[str]] = {}
    for issue in issues:
        by_entity.setdefault(issue.entity_id or "", []).append(issue.message)
    expected = {entity: sorted(found) for entity, found in by_entity.items()}

    reported = {
        entry["id"]: sorted(e["message"] for e in entry["errors"])
        for entry in report["results"]
        if entry["errors"]
    }
    assert reported == expected
    assert report["invalid"] == len(expected)


def test_a_facade_over_a_supplied_spec_is_checked_against_that_spec() -> None:
    listed = SpecLoader().load_profile("1.2", "miappe")
    unlisted = ProfileFacade(
        "unlisted", spec=listed.model_copy(update={"name": "unlisted"})
    )

    supplied = _messages(_validate(unlisted, _investigation_with_a_dangling_reference))
    by_name = _messages(
        _validate(
            ProfileFacade("miappe", "1.2"), _investigation_with_a_dangling_reference
        )
    )

    assert not [m for ms in supplied.values() for m in ms if "Unknown entity" in m]
    assert supplied == by_name
