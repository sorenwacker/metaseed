"""A new entity's parent is decided once, by the engine's store.

The memory repository (behind the MCP tools and the web interface) found the
parent from reference fields with a copy of the store's lookup, filled the
child's reference to the parent itself, and the MCP ``create_entity`` tool had
a third copy of the lookup. The copies disagreed: the repository filled the
reference with the parent's identifier field, the store with the field the
reference names, and since the store fills only an empty field, the
repository's value won (review finding 28).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from mcp.server.fastmcp import FastMCP

from metaseed import MetaseedClient
from metaseed.agent.mcp.context import MCPContext
from metaseed.agent.mcp.tools.entities import register_entity_tools
from metaseed.engine.store import EntityStore
from metaseed.repositories.memory import MemoryEntityRepository
from metaseed.session.dataset_manager import DatasetManagerFactory
from metaseed.session.entities import EntityService
from metaseed.session.state import AppState

#: A Sample refers to its Study by ``alias``, which is not the Study's identifier.
PROFILE = """\
spec_version: '0.1'
version: '1.0'
name: test-alias-reference
display_name: Alias reference
description: A reference to a field that is not the target's identifier.
root_entity: Study
entities:
  Study:
    description: A study.
    fields:
      - name: identifier
        type: string
        is_identifier: true
      - name: alias
        type: string
      - name: samples
        type: list
        items: Sample
  Sample:
    description: A sample.
    fields:
      - name: name
        type: string
        is_identifier: true
      - name: study_ref
        type: string
        reference: Study.alias
"""


@pytest.fixture
def state(tmp_path: Path) -> AppState:
    path = tmp_path / "profile.yaml"
    path.write_text(PROFILE)
    client = MetaseedClient.from_yaml(path)
    session = AppState()
    session.profile, session.version = client.profile, client.version
    session.client = client
    return session


def _study(state: AppState) -> str:
    created = MemoryEntityRepository(state).create_entity(
        "Study", {"identifier": "test-S1", "alias": "test-study-alias"}
    )
    return created.id


def test_the_reference_takes_the_field_it_names(state: AppState) -> None:
    study = _study(state)
    sample = MemoryEntityRepository(state).create_entity(
        "Sample", {"name": "test-sample"}, parent_id=study
    )
    assert sample.data["study_ref"] == "test-study-alias"


def _mcp_create(state: AppState, entity_type: str, data: dict) -> dict:
    context = MCPContext(
        state=state,
        get_entity_service=lambda: EntityService(MemoryEntityRepository(state)),
        dataset_factory=DatasetManagerFactory(),
    )
    mcp = FastMCP(name="test")
    register_entity_tools(mcp, lambda: context)
    create = mcp._tool_manager._tools["create_entity"].fn
    return json.loads(create(entity_type=entity_type, data=json.dumps(data)))


def _mcp_parent(state: AppState, data: dict) -> str | None:
    """The parent the MCP ``create_entity`` tool placed a Sample under."""
    created = _mcp_create(state, "Sample", data)
    return state.nodes_by_id[created["id"]].parent_id


@pytest.fixture
def resolutions(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every parent found from references, by the store's one lookup."""
    found: list[str] = []
    lookup = EntityStore.parent_from_references

    def recording(self, entity_type, data):
        parent = lookup(self, entity_type, data)
        found.append(parent)
        return parent

    monkeypatch.setattr(EntityStore, "parent_from_references", recording)
    return found


@pytest.mark.parametrize(
    "create",
    [
        pytest.param(
            lambda state, data: (
                MemoryEntityRepository(state).create_entity("Sample", data).parent_id
            ),
            id="the memory repository",
        ),
        pytest.param(
            _mcp_parent,
            id="the MCP create_entity tool",
        ),
    ],
)
def test_every_creation_path_finds_the_parent_by_the_one_lookup(
    state: AppState, resolutions: list[str], create
) -> None:
    study = _study(state)
    resolutions.clear()
    parent = create(state, {"name": "test-sample", "study_ref": "test-study-alias"})
    assert parent == study
    assert resolutions == [study], "the parent was found by a lookup of its own"


def test_the_client_finds_the_parent_by_the_one_lookup(
    tmp_path: Path, resolutions: list[str]
) -> None:
    path = tmp_path / "profile.yaml"
    path.write_text(PROFILE)
    client = MetaseedClient.from_yaml(path)
    study = client.create_entity(
        "Study", {"identifier": "test-S1", "alias": "test-study-alias"}
    )
    resolutions.clear()
    sample = client.create_entity(
        "Sample", {"name": "test-sample", "study_ref": "test-study-alias"}
    )
    assert sample.parent_id == study.id
    assert resolutions == [study.id]
