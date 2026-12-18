"""A dataset must survive Excel export and import unchanged.

The export is only "an option to be exported" if what comes back is the same
dataset: same entities, same tree, same values -- including the ones Excel
loves to mangle (gene names, leading zeros) and the scalar lists the export
joins into one cell.
"""

from __future__ import annotations

from metaseed import MetaseedClient
from metaseed.session.dataset_manager import DatasetManagerFactory
from metaseed.session.datasets import import_payload
from metaseed.session.state import AppState
from metaseed.ui.services.export import export_to_bytes
from metaseed.workbook.reader import workbook_to_payload


def _exported_state() -> bytes:
    state = AppState(profile="miappe", version="1.1")
    facade = state.get_or_create_facade()
    inv = facade.Investigation.create(
        unique_id="0001", title="SEPT1 trial", skip_validation=True
    )
    inv_node = state.add_node("Investigation", inv)
    study = facade.Study.create(
        unique_id="st-01",
        title="field study",
        investigation_id="0001",
        observation_unit_level_hierarchy=["block", "plot"],
        skip_validation=True,
    )
    state.add_node("Study", study, parent_id=inv_node.id)
    return export_to_bytes(state).getvalue()


def _reimport(raw: bytes) -> list[dict]:
    fresh = AppState(profile="miappe", version="1.1")
    payload = workbook_to_payload(
        raw, profile="miappe", version="1.1", facade=fresh.get_or_create_facade()
    )
    info = import_payload(DatasetManagerFactory().get_manager(fresh), payload)
    assert info["entity_count"] == 2, info
    client = MetaseedClient.from_facade(fresh.get_or_create_facade())
    return client.serialize()["entities"]


def test_the_tree_and_the_fragile_values_survive() -> None:
    entities = _reimport(_exported_state())
    by_type = {e["_type"]: e for e in entities}
    assert set(by_type) == {"Investigation", "Study"}
    # The values Excel mangles when cells are not text.
    assert by_type["Investigation"]["unique_id"] == "0001"
    assert by_type["Investigation"]["title"] == "SEPT1 trial"
    # The tree, carried by the _parent column.
    assert by_type["Study"]["_parent_unique_id"] == "0001"


def test_a_scalar_list_splits_back_into_a_list() -> None:
    entities = _reimport(_exported_state())
    study = next(e for e in entities if e["_type"] == "Study")
    assert study["observation_unit_level_hierarchy"] == ["block", "plot"]


def test_a_workbook_from_another_profile_is_refused_naming_its_sheets() -> None:
    import pytest

    raw = _exported_state()
    other = AppState(profile="darwin-core", version="1.0")
    with pytest.raises(ValueError, match="different profile") as refusal:
        workbook_to_payload(
            raw,
            profile="darwin-core",
            version="1.0",
            facade=other.get_or_create_facade(),
        )
    # MIAPPE's Event and Location sheets share their names with Darwin Core, so
    # the message names both what it read and found empty and what is foreign.
    assert "Event, Location" in str(refusal.value)
    assert "Investigation" in str(refusal.value)


def test_an_untouched_empty_export_is_refused_naming_the_empty_sheets() -> None:
    """The sheets match, so this is not another profile's workbook: the person
    typed nothing into it, and the message says where a row was expected."""
    import pytest

    state = AppState(profile="miappe", version="1.2")
    raw = export_to_bytes(state).getvalue()
    with pytest.raises(ValueError, match="hold no rows") as refusal:
        workbook_to_payload(
            raw,
            profile="miappe",
            version="1.2",
            facade=state.get_or_create_facade(),
        )
    assert "Investigation" in str(refusal.value)
    assert "different profile" not in str(refusal.value)
