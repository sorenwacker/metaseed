"""A saved table row updates a child of the open record, never a record elsewhere.

A new row carries no record id, so Save looked for a stored record with the
row's `unique_id` or `alias`, and searched the whole dataset. A row added in one
Study's table with an identifier another Study's record already used overwrote
that record, which stayed under the other Study with the new Study's values;
the Study the row was added to got nothing and no error was shown.
"""

from __future__ import annotations

from metaseed.session.state import AppState
from metaseed.ui.helpers.validation import materialize_nested_children


def _two_studies() -> tuple[AppState, object, object, object]:
    state = AppState(profile="miappe", version="1.2")
    facade = state.get_or_create_facade()
    investigation = state.add_node(
        "Investigation", facade.Investigation.create(unique_id="INV-1", title="Test")
    )
    studies = [
        state.add_node(
            "Study",
            facade.Study.create(unique_id=uid, investigation_id="INV-1", title=uid),
            parent_id=investigation.id,
        )
        for uid in ("STUDY-A", "STUDY-B")
    ]
    material = state.add_node(
        "BiologicalMaterial",
        facade.BiologicalMaterial.create(
            unique_id="BM-1", study_id="STUDY-A", organism="NCBITaxon:3702"
        ),
        parent_id=studies[0].id,
        parent_field="biological_materials",
    )
    return state, studies[0], studies[1], material


def _save_rows(state: AppState, study: object, rows: list[dict]) -> None:
    state.current_nested_items = {"biological_materials": rows}
    materialize_nested_children(
        state=state,
        facade=state.get_or_create_facade(),
        node_id=study.id,
        entity_type="Study",
        parent_identifier=study.instance.unique_id,
    )


def _materials_under(state: AppState, study: object) -> list[tuple[str, str, str]]:
    return sorted(
        (n.instance.unique_id, n.instance.study_id, n.instance.organism)
        for n in state.nodes_by_id.values()
        if n.entity_type == "BiologicalMaterial" and n.parent_id == study.id
    )


def test_a_new_row_does_not_overwrite_a_record_under_another_parent() -> None:
    state, study_a, study_b, _material = _two_studies()

    _save_rows(state, study_b, [{"unique_id": "BM-1", "organism": "NCBITaxon:4081"}])

    assert _materials_under(state, study_a) == [("BM-1", "STUDY-A", "NCBITaxon:3702")]
    assert _materials_under(state, study_b) == [("BM-1", "STUDY-B", "NCBITaxon:4081")]


def test_a_new_row_still_updates_the_open_records_own_child() -> None:
    """Matching a row to a stored child by its identifier stays, within the parent."""
    state, study_a, _study_b, material = _two_studies()

    _save_rows(state, study_a, [{"unique_id": "BM-1", "organism": "NCBITaxon:4081"}])

    assert _materials_under(state, study_a) == [("BM-1", "STUDY-A", "NCBITaxon:4081")]
    assert material.id in state.nodes_by_id, "the stored record was updated in place"
