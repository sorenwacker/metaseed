"""Every surface that describes a field reports one description (finding 8).

``EntityHelper.field_info``, the MCP ``_field_to_dict`` with ``get_field_spec``'s
extras, the MCP entity resource, the client's ``FieldInfo``, and the Spec
Builder's diagram (its page and its refresh route) each built the dictionary
themselves, and they had drifted: ``get_field_spec`` did not report
``ontologies``, the list ``validate_ontology_terms`` looks a term up in, so an
agent asking which ontology to search was not told.
"""

from __future__ import annotations

import dataclasses
import json
import re

import pytest
from fastapi.testclient import TestClient

from metaseed import MetaseedClient
from metaseed.agent.mcp.server import create_server, set_mcp_state
from metaseed.session.state import AppState
from metaseed.specs.loader import SpecLoader
from metaseed.ui.app import create_app

PROFILE, VERSION = "miappe", "1.2"
#: A field declaring ``ontologies``: the key the copies had dropped.
ENTITY, FIELD = "ObservedVariable", "trait_accession_number"
#: What the Spec Builder's diagram draws from, a subset of the description.
GRAPH_KEYS = ("name", "type", "required", "items", "reference")


@pytest.fixture(scope="module")
def spec():
    return SpecLoader().load_profile(VERSION, PROFILE)


@pytest.fixture
def tools():
    server = create_server()
    set_mcp_state(AppState(profile=PROFILE, version=VERSION))
    return server


def _engine(entity: str, field: str) -> dict:
    client = MetaseedClient(PROFILE, VERSION)
    return client._graph.require_helper(entity).field_info(field)


def test_the_engine_reports_where_a_term_is_looked_up() -> None:
    assert _engine(ENTITY, FIELD)["ontologies"] == ["to", "co_321"]


def test_get_field_spec_reports_the_engines_description(tools, spec) -> None:
    get_field_spec = tools._tool_manager._tools["get_field_spec"].fn
    for field in spec.entities[ENTITY].fields:
        reported = json.loads(get_field_spec(entity_type=ENTITY, field_name=field.name))
        assert reported == _engine(ENTITY, field.name), field.name


def test_get_profile_schema_reports_the_engines_description(tools) -> None:
    get_profile_schema = tools._tool_manager._tools["get_profile_schema"].fn
    schema = json.loads(get_profile_schema(profile=PROFILE, version=VERSION))
    fields = schema["entities"][ENTITY]["fields"]
    assert fields == [_engine(ENTITY, f["name"]) for f in fields]


def test_the_entity_resource_reports_the_engines_description(tools) -> None:
    resource = tools._resource_manager._templates[
        "profile://{name}/{version}/entity/{entity}"
    ]
    fields = json.loads(resource.fn(name=PROFILE, version=VERSION, entity=ENTITY))[
        "fields"
    ]
    assert fields == [_engine(ENTITY, f["name"]) for f in fields]


def test_the_clients_field_info_carries_every_key_of_the_description() -> None:
    client = MetaseedClient(PROFILE, VERSION)
    (info,) = [f for f in client.get_entity_fields(ENTITY) if f.name == FIELD]
    reported = {k: v for k, v in dataclasses.asdict(info).items() if v is not None}
    assert reported == _engine(ENTITY, FIELD)


def test_the_spec_builder_diagram_draws_from_the_description() -> None:
    client = TestClient(create_app(AppState()))
    page = client.post(f"/spec-builder/clone/{PROFILE}/{VERSION}").text
    refreshed = client.get("/spec-builder/graph-data").json()["entities"]
    expected = [
        {k: _engine(ENTITY, f["name"]).get(k) for k in GRAPH_KEYS}
        for f in refreshed[ENTITY]["fields"]
    ]
    assert refreshed[ENTITY]["fields"] == expected
    on_page = re.search(r"const entities = (\{.*?\});\n", page, re.DOTALL)
    assert on_page, "the page carries the diagram's entities"
    assert json.loads(on_page.group(1))[ENTITY]["fields"] == expected


def test_only_describe_turns_a_field_into_a_description() -> None:
    """A dictionary keyed ``"type"`` from a field's type is built in one place."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    builds = re.compile(r"""["']type["']\s*:\s*[\w.]+\.type\.value""")
    offenders = [
        f"{path.relative_to(root)}:{number}"
        for base in (root / "src", root / "packages")
        for path in sorted(base.rglob("*.py"))
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if builds.search(line) and path.name != "schema.py"
    ]
    assert not offenders, f"describe a field with FieldSpec.describe(): {offenders}"
