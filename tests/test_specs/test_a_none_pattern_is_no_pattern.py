"""A pattern that is the text ``None`` is no pattern (#541).

The Spec Builder rendered an unset pattern as ``None`` in its input whenever a
field had another constraint, and saving the field stored it. As a regular
expression it refused every value, the field's own allowed values included.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed import MetaseedClient
from metaseed.session.state import AppState
from metaseed.specs.schema import Constraints
from metaseed.ui.app import create_app


def test_a_stored_none_pattern_is_read_as_no_pattern() -> None:
    assert Constraints(enum=["x"], pattern="None").pattern is None


def test_a_field_with_a_stored_none_pattern_accepts_its_values() -> None:
    spec = {
        "name": "test-none-pattern",
        "version": "1.0",
        "root_entity": "A",
        "entities": {
            "A": {
                "fields": [
                    {"name": "id", "type": "string", "required": True},
                    {
                        "name": "kind",
                        "type": "string",
                        "constraints": {"enum": ["x", "y"], "pattern": "None"},
                    },
                    {
                        "name": "agents",
                        "type": "list",
                        "constraints": {"pattern": "None"},
                    },
                ]
            }
        },
    }

    client = MetaseedClient.from_spec(spec)

    entity = client.create_entity("A", {"id": "1", "kind": "x", "agents": ["a"]})

    assert entity["kind"] == "x"


def test_the_field_form_leaves_an_unset_pattern_empty() -> None:
    client = TestClient(create_app(AppState()))
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Thing"})
    client.post(
        "/spec-builder/entity/Thing/field",
        data={"name": "kind", "field_type": "string"},
    )
    client.put(
        "/spec-builder/entity/Thing/field/0",
        data={
            "name": "kind",
            "field_type": "string",
            "enum_values": "x, y",
            "pattern": "",
        },
    )

    html = client.get("/spec-builder/entity/Thing/field/0").text

    pattern_input = html.split('name="pattern"')[1].split(">")[0]
    assert 'value=""' in pattern_input, pattern_input
