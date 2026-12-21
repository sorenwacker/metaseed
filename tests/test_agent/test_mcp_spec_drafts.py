"""The Spec Builder MCP tools edit drafts addressed by name, in a store the host supplies.

ADR 011. metaseed's server keeps drafts in the session; a host such as
metaseed-hub registers the same tools with its own store. These tests pin the
addressing, the per-call store, the commit of whole edits only, and the tools
that write to the server's machine.
"""

from __future__ import annotations

import asyncio
import copy
import inspect
import json
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest
from mcp.server.fastmcp import FastMCP

from metaseed.agent.mcp.server import create_server, reset_mcp_state
from metaseed.agent.mcp.spec_drafts import DraftEntry, SpecDraftStore
from metaseed.agent.mcp.tools.spec_builder import register_spec_builder_tools
from metaseed.specs.builder import SpecBuilder
from tests.test_agent.helpers import get_tool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from metaseed.specs.schema import ProfileSpec


def run(server, tool: str, **kwargs) -> str:
    """Invoke a registered tool as an MCP client would and return its text."""
    fn = get_tool(server, tool)
    assert fn is not None, f"{tool} not registered"
    return asyncio.run(fn(**kwargs))


def call(server, tool: str, **kwargs) -> dict:
    return json.loads(run(server, tool, **kwargs))


@pytest.fixture
def server():
    reset_mcp_state()
    yield create_server("test-spec-drafts")
    reset_mcp_state()


class TestDraftsInTheSession:
    def test_two_drafts_are_edited_independently(self, server) -> None:
        call(server, "spec_create", name="test-one", version="0.1")
        call(server, "spec_create", name="test-two", version="0.1")

        call(server, "spec_add_entity", draft="test-one", entity="Study")
        call(server, "spec_add_entity", draft="test-two", entity="Sample")

        assert list(call(server, "spec_status", draft="test-one")["entities"]) == [
            "Study"
        ]
        assert list(call(server, "spec_status", draft="test-two")["entities"]) == [
            "Sample"
        ]

    def test_a_new_draft_under_a_name_in_use_is_refused(self, server) -> None:
        call(server, "spec_create", name="test-one", version="0.1")
        call(server, "spec_add_entity", draft="test-one", entity="Study")

        result = call(server, "spec_create", name="test-one", version="0.2")

        assert "test-one" in result["error"]
        assert "Study" in call(server, "spec_status", draft="test-one")["entities"]

    def test_a_draft_the_store_does_not_hold_is_named_in_the_error(
        self, server
    ) -> None:
        result = call(server, "spec_status", draft="test-missing")

        assert "test-missing" in result["error"]

    def test_an_edit_replies_with_the_address_the_summary_and_the_issues(
        self, server
    ) -> None:
        call(server, "spec_create", name="test-one", version="0.1")

        result = call(server, "spec_add_entity", draft="test-one", entity="Study")

        assert result["draft"] == "test-one"
        assert result["entities"] == {"Study": []}
        assert (
            result["issues"]
            == SpecBuilder.from_spec(_spec(server, "test-one")).validate()
        )

    def test_renaming_moves_the_draft_to_its_new_name(self, server) -> None:
        call(server, "spec_create", name="test-one", version="0.1")

        result = call(
            server, "spec_set_metadata", draft="test-one", name="test-renamed"
        )

        assert result["draft"] == "test-renamed"
        assert "error" in call(server, "spec_status", draft="test-one")
        assert (
            call(server, "spec_status", draft="test-renamed")["name"] == "test-renamed"
        )

    def test_renaming_onto_another_draft_is_refused(self, server) -> None:
        call(server, "spec_create", name="test-one", version="0.1")
        call(server, "spec_create", name="test-two", version="0.1")

        result = call(server, "spec_set_metadata", draft="test-one", name="test-two")

        assert "test-two" in result["error"]
        assert call(server, "spec_status", draft="test-one")["name"] == "test-one"

    def test_a_draft_takes_the_name_it_is_given(self, server) -> None:
        result = call(
            server, "spec_clone", profile="miappe", version="1.2", name="test-mine"
        )

        assert result["draft"] == "test-mine"
        assert result["name"] == "test-mine"

    def test_the_drafts_are_listed_and_one_is_discarded(self, server) -> None:
        call(server, "spec_create", name="test-one", version="0.1")
        call(server, "spec_create", name="test-two", version="0.2")

        listed = json.loads(run(server, "list_spec_drafts"))
        assert listed == [
            {"draft": "test-one", "name": "test-one", "version": "0.1"},
            {"draft": "test-two", "name": "test-two", "version": "0.2"},
        ]

        assert call(server, "spec_delete_draft", draft="test-one") == {
            "deleted": "test-one"
        }
        assert [d["draft"] for d in json.loads(run(server, "list_spec_drafts"))] == [
            "test-two"
        ]

    def test_the_session_keeps_the_drafts_by_name(self, server) -> None:
        from metaseed.agent.mcp.server import get_mcp_state

        call(server, "spec_create", name="test-one", version="0.1")

        assert list(get_mcp_state().spec_drafts) == ["test-one"]


class TestALoadedProfileIsNotEditedInPlace:
    def test_a_named_clone_leaves_the_loaded_profile_its_name(self, server) -> None:
        """The loader hands every caller the same parsed profile (#311); a clone
        named on creation renamed the built-in for every later caller in the
        process (moved from metaseed-hub, where the copy was kept)."""
        from metaseed.specs.loader import SpecLoader

        reply = call(
            server, "spec_clone", profile="miappe", version="1.1", name="test-extended"
        )

        assert reply["draft"] == "test-extended"
        assert SpecLoader().load_profile("1.1", "miappe").name == "miappe"


def _spec(server, draft: str) -> ProfileSpec:
    return SpecBuilder.from_yaml(run(server, "spec_preview_yaml", draft=draft)).spec


class _HostStore:
    """A host's store: one account's drafts, with every call it receives recorded."""

    def __init__(self, drafts: dict[str, ProfileSpec], log: list[str]) -> None:
        self._drafts = drafts
        self.log = log

    async def create(self, name, spec, *, template_source=None) -> str:
        self.log.append(f"create {name} {template_source}")
        if name in self._drafts:
            raise ValueError(f"taken: {name}")
        self._drafts[name] = spec
        return name

    async def open(self, draft: str) -> SpecBuilder:
        self.log.append(f"open {draft}")
        if draft not in self._drafts:
            raise ValueError(f"not yours: {draft}")
        return SpecBuilder.from_spec(copy.deepcopy(self._drafts[draft]))

    async def commit(self, draft: str, builder: SpecBuilder) -> str:
        self.log.append(f"commit {draft}")
        del self._drafts[draft]
        self._drafts[builder.spec.name] = builder.spec
        return builder.spec.name

    async def delete(self, draft: str) -> None:
        self.log.append(f"delete {draft}")
        del self._drafts[draft]

    async def drafts(self) -> list[DraftEntry]:
        return [
            DraftEntry(name=n, version=s.version, address=n)
            for n, s in self._drafts.items()
        ]

    async def profile(self, profile: str, version: str) -> ProfileSpec:
        self.log.append(f"profile {profile} {version}")
        return SpecBuilder.empty(profile, version, description="published").spec


@pytest.fixture
def host():
    """A FastMCP server with the tools registered on a host store, and its log."""
    drafts: dict[str, ProfileSpec] = {}
    log: list[str] = []

    @asynccontextmanager
    async def open_store() -> AsyncIterator[SpecDraftStore]:
        log.append("caller")
        yield _HostStore(drafts, log)

    mcp = FastMCP("test-host")
    register_spec_builder_tools(mcp, open_store)
    return mcp, log


class TestAHostsStore:
    def test_the_host_store_satisfies_the_port(self) -> None:
        assert isinstance(_HostStore({}, []), SpecDraftStore)

    def test_each_call_opens_the_callers_store(self, host) -> None:
        mcp, log = host

        call(mcp, "spec_create", name="test-one", version="0.1")
        call(mcp, "spec_status", draft="test-one")

        assert log.count("caller") == 2

    def test_an_edit_is_opened_and_committed_once(self, host) -> None:
        mcp, log = host
        call(mcp, "spec_create", name="test-one", version="0.1")
        log.clear()

        call(mcp, "spec_add_entity", draft="test-one", entity="Study")

        assert log == ["caller", "open test-one", "commit test-one"]

    def test_a_refused_edit_is_not_committed(self, host) -> None:
        mcp, log = host
        call(mcp, "spec_create", name="test-one", version="0.1")
        log.clear()

        result = call(mcp, "spec_set_root_entity", draft="test-one", entity="Ghost")

        assert "Ghost" in result["error"]
        assert "commit test-one" not in log

    def test_a_refusal_of_the_store_reaches_the_caller(self, host) -> None:
        mcp, _ = host

        result = call(mcp, "spec_add_entity", draft="test-other", entity="Study")

        assert result == {"error": "not yours: test-other"}

    def test_a_clone_comes_from_the_hosts_profiles(self, host) -> None:
        mcp, log = host

        result = call(mcp, "spec_clone", profile="test-published", version="2.0")

        assert "profile test-published 2.0" in log
        assert "create test-published ('test-published', '2.0')" in log
        assert result["draft"] == "test-published"

    def test_a_host_without_local_files_offers_no_tool_that_writes_them(
        self, host
    ) -> None:
        mcp, _ = host
        tools = mcp._tool_manager._tools

        assert "spec_save" not in tools
        assert (
            "output_path" not in inspect.signature(tools["spec_export"].fn).parameters
        )

    def test_metaseeds_own_server_writes_local_files(self, server) -> None:
        tools = server._tool_manager._tools

        assert "spec_save" in tools
        assert "output_path" in inspect.signature(tools["spec_export"].fn).parameters
