"""MCP reference auto-fill fills only what it can know (#814).

With exactly one candidate in the dataset, ``create_entity`` and
``batch_create`` fill a single-valued reference to another entity type the
caller left out. A list-valued reference got the candidate's scalar identifier,
so validation failed on a field the caller never sent; ``[]`` sent by the
caller was overwritten the same way; and a reference to the entity's own type
linked the record to an unrelated one.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from metaseed.agent.mcp.server import create_server, reset_mcp_state, set_mcp_state
from metaseed.session.state import AppState
from tests.test_agent.helpers import get_tool


class Session:
    def __init__(self, profile: str, version: str) -> None:
        self.state = AppState(profile=profile, version=version)
        set_mcp_state(self.state)
        server = create_server()
        self._create = get_tool(server, "create_entity")
        self._batch = get_tool(server, "batch_create")

    def create(
        self, entity_type: str, data: dict[str, Any], parent_id: str | None = None
    ) -> dict[str, Any]:
        return json.loads(
            self._create(
                entity_type=entity_type, data=json.dumps(data), parent_id=parent_id
            )
        )

    def batch(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        return json.loads(self._batch(entities=json.dumps(items)))

    def stored(self, node_id: str) -> dict[str, Any]:
        entity = self.state.get_or_create_facade().get_entity(node_id)
        return entity.instance.model_dump()


@pytest.fixture(autouse=True)
def _session_is_forgotten():
    """The bound session points at this test's datasets directory."""
    yield
    reset_mcp_state()


@pytest.fixture
def miappe() -> tuple[Session, str]:
    """A MIAPPE 1.1 study holding exactly one observation unit."""
    session = Session("miappe", "1.1")
    investigation = session.create(
        "Investigation", {"unique_id": "INV-1", "title": "I"}
    )
    study = session.create(
        "Study", {"unique_id": "ST-1", "title": "S"}, investigation["id"]
    )
    unit = session.create("ObservationUnit", {"unique_id": "OU-1"}, study["id"])
    assert "error" not in unit, unit
    return session, study["id"]


def test_a_list_reference_is_not_filled(miappe) -> None:
    session, study_id = miappe
    event = session.create(
        "Event", {"unique_id": "EV-1", "event_type": "watering"}, study_id
    )
    assert "error" not in event, event
    stored = session.stored(event["id"])
    assert not stored.get("observation_unit_ids")
    # The single-valued reference to another type is still filled.
    assert stored["study_id"] == "ST-1"


def test_an_empty_list_sent_stays_empty(miappe) -> None:
    session, study_id = miappe
    event = session.create(
        "Event",
        {"unique_id": "EV-2", "event_type": "watering", "observation_unit_ids": []},
        study_id,
    )
    assert "error" not in event, event
    assert session.stored(event["id"])["observation_unit_ids"] == []


def test_a_null_sent_is_not_filled(miappe) -> None:
    """Placed under no parent, nothing but auto-fill could set ``study_id``."""
    session, _study_id = miappe
    event = session.create(
        "Event",
        {
            "unique_id": "EV-3",
            "event_type": "watering",
            "study_id": None,
            "observation_unit_ids": [],
        },
    )
    assert "error" not in event, event
    assert session.stored(event["id"]).get("study_id") is None


def test_batch_create_follows_the_same_rule(miappe) -> None:
    session, study_id = miappe
    answer = session.batch(
        [
            {
                "entity_type": "Event",
                "data": {"unique_id": "EV-4", "event_type": "watering"},
                "parent_id": study_id,
            }
        ]
    )
    (row,) = answer["results"]
    assert row["status"] == "created", row
    assert not session.stored(row["id"]).get("observation_unit_ids")


def test_a_reference_to_the_own_type_is_not_filled() -> None:
    """Darwin Core ``Event.parentEventID`` names another Event; the one Event
    in the dataset belongs to another occurrence and is no parent of this one."""
    session = Session("darwin-core", "1.0")
    first = session.create(
        "Occurrence", {"occurrenceID": "O-1", "basisOfRecord": "HumanObservation"}
    )
    second = session.create(
        "Occurrence", {"occurrenceID": "O-2", "basisOfRecord": "HumanObservation"}
    )
    event = session.create("Event", {"eventID": "E-1"}, first["id"])
    assert "error" not in event, event

    other = session.create("Event", {"eventID": "E-2"}, second["id"])

    assert "error" not in other, other
    stored = session.stored(other["id"])
    assert stored["occurrenceID"] == "O-2"
    assert not stored.get("parentEventID")
