"""The MCP validate tools report what the one validator reports (#710).

``validate_dataset`` and ``validate_entity`` ran a loop of their own: per-entity
checks only, the profile looked up by name. It is the loop the Validate button
once had (#636), with both of its defects: a reference to a record that does
not exist went unreported, and a facade over a supplied spec had every entity
reported unknown. The server instructions tell an agent to finish with
``validate_dataset``, so the agent was told such a dataset was valid.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from metaseed import MetaseedClient
from metaseed.agent.mcp.server import create_server, reset_mcp_state, set_mcp_state
from metaseed.facade import ProfileFacade
from metaseed.session.state import AppState
from metaseed.specs.loader import SpecLoader
from tests.test_ui.test_the_validate_button_is_the_one_validator import (
    _investigation_with_a_dangling_reference,
)


@pytest.fixture
def ask():
    """Run an MCP tool on a session holding ``facade`` with the dataset built."""

    def _ask(facade: ProfileFacade, tool: str, **arguments: Any) -> dict[str, Any]:
        state = AppState()
        state.profile, state.version = facade.profile, facade.version
        state.facade = facade
        _investigation_with_a_dangling_reference(state)
        set_mcp_state(state)
        if "node_type" in arguments:
            wanted = arguments.pop("node_type")
            arguments["node_id"] = next(
                n.id for n in state.nodes_by_id.values() if n.entity_type == wanted
            )
        found = create_server()._tool_manager._tools[tool]
        return json.loads(found.fn(**arguments))

    reset_mcp_state()
    yield _ask
    reset_mcp_state()


def _by_record(report: dict[str, Any]) -> dict[str, list[str]]:
    return {
        entry["id"]: sorted(e["message"] for e in entry["errors"])
        for entry in report["results"]
        if entry["errors"]
    }


def test_validate_dataset_reports_a_dangling_reference(ask) -> None:
    report = ask(ProfileFacade("miappe", "1.2"), "validate_dataset")

    messages = [m for found in _by_record(report).values() for m in found]
    assert any("STU-9" in message for message in messages), report


def test_validate_dataset_reports_what_validate_reports(ask) -> None:
    facade = ProfileFacade("miappe", "1.2")
    report = ask(facade, "validate_dataset")

    expected: dict[str, list[str]] = {}
    for issue in MetaseedClient.from_facade(facade).validate().issues:
        expected.setdefault(issue.entity_id or "", []).append(issue.message)
    assert _by_record(report) == {k: sorted(v) for k, v in expected.items()}
    assert report["invalid"] == len(expected)


def test_validate_entity_reports_its_dangling_reference(ask) -> None:
    report = ask(
        ProfileFacade("miappe", "1.2"), "validate_entity", node_type="ObservationUnit"
    )

    assert any("STU-9" in e["message"] for e in report["errors"]), report


def test_a_facade_over_a_supplied_spec_is_checked_against_that_spec(ask) -> None:
    listed = SpecLoader().load_profile("1.2", "miappe")
    unlisted = ProfileFacade(
        "unlisted", spec=listed.model_copy(update={"name": "unlisted"})
    )

    report = ask(unlisted, "validate_dataset")

    messages = [m for found in _by_record(report).values() for m in found]
    assert not [m for m in messages if "Unknown entity" in m], messages


def test_no_mcp_tool_validates_records_one_by_one() -> None:
    """A per-entity validator called from a tool is how the loop came back."""
    from pathlib import Path

    import metaseed.agent.mcp as package

    per_entity = ("validate_entity_with_report(", "validators import validate_entity")
    offenders = [
        str(path)
        for path in sorted(Path(package.__file__).parent.rglob("*.py"))
        if any(call in path.read_text(encoding="utf-8") for call in per_entity)
    ]
    assert not offenders, offenders
