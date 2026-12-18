"""``dataset validate-links`` and ``validate_relationships`` print one report.

Finding 19: the command's docstring called it "the same check the
``validate_relationships`` MCP tool reports", but the command listed only
entities standing at the top of the dataset that the profile places under a
parent, and the tool only the links left unset (an empty reference list, an
entity nothing references, a container with no child). A dataset with gaps
passed the command silently; one with a stray entity passed the tool.
"""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.agent.mcp.server import create_server, reset_mcp_state, set_mcp_state
from metaseed.cli import app
from metaseed.repositories.dataset_repository import DatasetData
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.state import AppState

NAME = "test-link-report"


@pytest.fixture
def saved() -> str:
    """An Investigation with a Study, and a Study whose Investigation is not there."""
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "I"})
    client.create_entity(
        "Study",
        {"unique_id": "STU-1", "investigation_id": "INV-1", "title": "S"},
        parent_id=inv.id,
    )
    client.create_entity(
        "Study",
        # Its reference matches no Investigation, so no load places it.
        {"unique_id": "STU-2", "investigation_id": "INV-404", "title": "Stray"},
        skip_validation=True,
    )
    FilesystemDatasetRepository().save(
        NAME,
        DatasetData(
            name=NAME,
            profile="miappe",
            version="1.2",
            entities=client._graph.to_dict(),
        ),
    )
    return NAME


def _cli(name: str) -> tuple[int, dict]:
    result = CliRunner().invoke(app, ["dataset", "validate-links", name])
    return result.exit_code, json.loads(result.stdout)


@pytest.fixture(autouse=True)
def _mcp_state_of_its_own():
    """The MCP state holds this test's datasets directory; later tests must not."""
    yield
    reset_mcp_state()


def _mcp(name: str) -> dict:
    set_mcp_state(AppState(profile="miappe", version="1.2"))
    tools = create_server()._tool_manager._tools
    tools["load_dataset"].fn(name=name)
    return json.loads(tools["validate_relationships"].fn())


def test_both_surfaces_print_one_report(saved: str) -> None:
    exit_code, cli = _cli(saved)
    mcp = _mcp(saved)

    assert cli["unplaced"] == mcp["unplaced"]
    assert cli["warnings"] == mcp["warnings"]
    assert [u["label"] for u in cli["unplaced"]] == ["STU-2"]
    assert ("Study", "no ObservationUnit linked") in {
        (w["type"], w["issue"]) for w in cli["warnings"]
    }
    assert exit_code != 0, "an unplaced entity fails the command"


def test_gaps_alone_are_advice(saved: str) -> None:
    """A dataset whose every entity is placed passes, and still hears its gaps."""
    repository = FilesystemDatasetRepository()
    data = repository.load(saved)
    data.entities = [e for e in data.entities if "STU-2" not in json.dumps(e)]
    repository.save(saved, data)

    exit_code, cli = _cli(saved)

    assert exit_code == 0, cli
    assert cli["unplaced"] == []
    assert cli["warnings"]
