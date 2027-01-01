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
from metaseed.session.state import AppState
from metaseed.specs.loader import SpecLoader
from metaseed.ui.app import create_app


def _validate(client: MetaseedClient, build: Any) -> dict[str, Any]:
    """``GET /api/validate`` over the dataset ``build`` adds to ``client``."""
    state = AppState()
    state.profile, state.version = client.profile, client.version
    state.client = client
    build(state)
    http = TestClient(create_app(state), base_url="http://127.0.0.1")
    response = http.get("/api/validate")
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
        {"unique_id": "OU-1", "study_id": "STU-1", "biological_material_id": "BM-9"},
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
        MetaseedClient("miappe", "1.2"), _investigation_with_a_dangling_reference
    )

    unit = _messages(report)["ObservationUnit"]
    assert any("BM-9" in message for message in unit), unit


def test_the_button_reports_what_validate_reports() -> None:
    client = MetaseedClient("miappe", "1.2")
    report = _validate(client, _investigation_with_a_dangling_reference)

    issues = client.validate().issues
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
    unlisted = MetaseedClient.from_spec(listed.model_copy(update={"name": "unlisted"}))

    supplied = _messages(_validate(unlisted, _investigation_with_a_dangling_reference))
    by_name = _messages(
        _validate(
            MetaseedClient("miappe", "1.2"), _investigation_with_a_dangling_reference
        )
    )

    assert not [m for ms in supplied.values() for m in ms if "Unknown entity" in m]
    assert supplied == by_name


class _Down:
    """A term source nobody can reach."""

    def get_term_sync(self, term_id):
        from metaseed.services.term_check import TermSourceUnavailableError

        raise TermSourceUnavailableError("term endpoint unreachable")

    def has_ontology_sync(self, ontology_id):
        from metaseed.services.term_check import TermSourceUnavailableError

        raise TermSourceUnavailableError("term endpoint unreachable")


def _investigation_with_a_trait(state: AppState) -> None:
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
        "ObservedVariable",
        {"unique_id": "VAR-1", "trait_accession_number": "TO:0000207"},
        parent_id=study.id,
        skip_validation=True,
    )


def test_the_button_lists_a_term_it_could_not_look_up_as_not_checked(
    term_sources,
) -> None:
    """An outage is said, not hidden and not counted against the record."""
    term_sources(_Down())

    report = _validate(MetaseedClient("miappe", "1.2"), _investigation_with_a_trait)

    assert [
        (w["entity_type"], w["labels"], w["field"]) for w in report["not_checked"]
    ] == [("ObservedVariable", ["VAR-1"], "trait_accession_number")]
    assert "could not be checked" in report["not_checked"][0]["message"]
    variable = next(
        r for r in report["results"] if r["entity_type"] == "ObservedVariable"
    )
    assert all(e["field"] != "trait_accession_number" for e in variable["errors"])


def _two_variables_with_one_trait(state: AppState) -> None:
    _investigation_with_a_trait(state)
    study = state.entity_tree[0].children[0]
    state.add_node(
        "ObservedVariable",
        {"unique_id": "VAR-2", "trait_accession_number": "TO:0000207"},
        parent_id=study.id,
        skip_validation=True,
    )


def test_a_term_held_by_several_records_is_listed_once(term_sources) -> None:
    """An outage leaves every record holding a term unchecked; listed per record,
    two species on 458 samples were 916 lines (no issue; found walking the UI)."""
    term_sources(_Down())

    report = _validate(MetaseedClient("miappe", "1.2"), _two_variables_with_one_trait)

    assert [
        (w["entity_type"], w["labels"], w["field"]) for w in report["not_checked"]
    ] == [("ObservedVariable", ["VAR-1", "VAR-2"], "trait_accession_number")]
