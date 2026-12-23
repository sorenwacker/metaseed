"""A record's parent link mirrors the tree (#879).

A MIAPPE 1.2 Study nested under an Investigation names it in
``investigation_id``. The forms saved whatever was typed there, so a Study
could claim one Investigation while it sat under another. The engine now sets
the link from the record the Study sits under, whatever the caller sent.
"""

from __future__ import annotations

from typing import Any

from metaseed import MetaseedClient

PROFILE, VERSION = "miappe", "1.2"


def _study_under_an_investigation(
    typed: str = "INV-9",
) -> tuple[MetaseedClient, Any, Any]:
    client = MetaseedClient(PROFILE, VERSION)
    investigation = client.create_entity(
        "Investigation", {"unique_id": "INV-1", "title": "Trial"}, skip_validation=True
    )
    study = client.create_entity(
        "Study",
        {"unique_id": "STU-1", "title": "Field study", "investigation_id": typed},
        parent_id=investigation.id,
        skip_validation=True,
    )
    return client, investigation, study


def test_a_record_added_under_a_parent_names_that_parent() -> None:
    client, _, study = _study_under_an_investigation(typed="INV-9")

    assert client.get_entity_data(study.id)["investigation_id"] == "INV-1"


def test_saving_a_record_with_another_parent_keeps_the_one_it_sits_under() -> None:
    client, _, study = _study_under_an_investigation()

    client.update_entity(
        study.id,
        {"unique_id": "STU-1", "title": "Field study", "investigation_id": "INV-9"},
        skip_validation=True,
    )

    assert client.get_entity_data(study.id)["investigation_id"] == "INV-1"


def test_renaming_the_parent_renames_the_link_of_its_children() -> None:
    client, investigation, study = _study_under_an_investigation()

    client.update_entity(
        investigation.id, {"unique_id": "INV-2", "title": "Trial"}, skip_validation=True
    )

    assert client.get_entity_data(study.id)["investigation_id"] == "INV-2"


def test_a_load_replaces_a_contradicting_link_and_reports_it() -> None:
    client, _, _ = _study_under_an_investigation()
    saved = client.serialize()
    (study,) = (e for e in saved["entities"] if e["_type"] == "Study")
    study["investigation_id"] = "INV-9"
    reports: list[Any] = []

    fresh = MetaseedClient(PROFILE, VERSION)
    fresh.load(saved, on_relink=reports.append)

    (root,) = fresh.get_roots()
    (loaded,) = fresh.get_children(root.id)
    assert fresh.get_entity_data(loaded.id)["investigation_id"] == "INV-1"
    assert [str(r) for r in reports] == [
        "Study STU-1: investigation_id INV-9 replaced by INV-1, the record that holds it"
    ]
