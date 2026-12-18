"""A row in a field the record does not own is kept in the record (#676).

An ISA Study lists OntologyAnnotation values in `design_descriptors`,
`characteristic_categories` and `unit_categories`; it owns none of them (`owns`
marks the fields a record contains). Save turned each row into a child record,
which no field of the Study holds: the record was written with no field, the
table no longer found it, and the row vanished after a Save that reported
success.
"""

from __future__ import annotations

from metaseed.session.nested_items import get_nested_items_for_edit
from metaseed.session.state import AppState
from metaseed.ui.helpers.validation import materialize_nested_children


def _study() -> tuple[AppState, object]:
    state = AppState(profile="isa", version="1.0")
    facade = state.get_or_create_facade()
    investigation = state.add_node(
        "Investigation", facade.Investigation.create(identifier="I-1", title="Test")
    )
    study = state.add_node(
        "Study",
        facade.Study.create(identifier="S-1", investigation_id="I-1", title="Test"),
        parent_id=investigation.id,
    )
    return state, study


def _save(state: AppState, study: object, rows: dict) -> object:
    state.current_nested_items = rows
    return materialize_nested_children(
        state=state,
        facade=state.get_or_create_facade(),
        node_id=study.id,
        entity_type="Study",
        parent_identifier="S-1",
    )


def test_a_value_row_stays_in_the_table_after_save() -> None:
    state, study = _study()

    result = _save(state, study, {"unit_categories": [{"term": "kilogram"}]})

    assert result.errors == []
    facade = state.get_or_create_facade()
    rows = get_nested_items_for_edit(state.nodes_by_id[study.id], facade.Study, facade)
    assert [row.get("term") for row in rows.get("unit_categories", [])] == ["kilogram"]


def test_a_value_row_is_stored_in_the_record_not_as_a_record_of_its_own() -> None:
    state, study = _study()

    _save(state, study, {"unit_categories": [{"term": "kilogram"}]})

    assert [n.entity_type for n in state.nodes_by_id.values()] == [
        "Investigation",
        "Study",
    ]
    stored = state.nodes_by_id[study.id].instance.model_dump()
    assert [u["term"] for u in stored["unit_categories"]] == ["kilogram"]


def test_an_owned_row_is_still_a_child_record() -> None:
    state, study = _study()

    _save(state, study, {"publications": [{"title": "A paper"}]})

    (paper,) = [n for n in state.nodes_by_id.values() if n.entity_type == "Publication"]
    assert (paper.parent_id, paper.parent_field) == (study.id, "publications")


def test_a_value_row_survives_writing_and_reopening() -> None:
    state, study = _study()
    _save(state, study, {"unit_categories": [{"term": "kilogram"}]})
    written = state.get_or_create_facade().to_dict()

    reopened = AppState(profile="isa", version="1.0")
    facade = reopened.get_or_create_facade()
    facade.load_from_dict(written)

    (stored,) = [n for n in reopened.nodes_by_id.values() if n.entity_type == "Study"]
    rows = get_nested_items_for_edit(stored, facade.Study, facade)
    assert [row.get("term") for row in rows["unit_categories"]] == ["kilogram"]
