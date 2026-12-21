"""``save_spec`` writes only a profile the loader reads back (#593).

The draft is changed in place, and Pydantic checks a model when it is built,
not when an attribute is assigned; the loader also refuses a rule naming a
field its entity lacks. The web Save and the MCP ``spec_save`` tool wrote such
drafts, and the profile then failed to load.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from metaseed.agent.mcp.server import create_server, reset_mcp_state
from metaseed.session.state import AppState
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.loader import SpecLoader
from metaseed.specs.persistence import save_spec
from metaseed.specs.schema import Constraints, FieldType
from metaseed.ui.app import create_app
from tests.test_agent.helpers import get_tool


def _profile(condition: str) -> dict[str, Any]:
    return {
        "spec_version": "0.7",
        "name": "test-save-loads",
        "version": "1.0",
        "display_name": "Test Save Loads",
        "root_entity": "Study",
        "entities": {
            "Study": {
                "fields": [
                    {"name": "title", "type": "string", "example": "Test Study"},
                    {"name": "people", "type": "list", "items": "Person"},
                ]
            },
            "Person": {
                "fields": [
                    {"name": "first_name", "type": "string", "example": "Test"},
                    {"name": "last_name", "type": "string", "example": "Person"},
                ]
            },
        },
        "validation_rules": [
            {
                "name": "person_name_required",
                "applies_to": ["Person"],
                "condition": condition,
            }
        ],
    }


_REFUSED = "(first_name AND last_name) OR name"
_LOADS = "first_name AND last_name"


@pytest.fixture
def specs_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A user specs directory this test owns."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    return tmp_path / "metaseed" / "specs"


def _builder(condition: str) -> SpecBuilder:
    return SpecBuilder.from_yaml(yaml.safe_dump(_profile(condition), sort_keys=False))


class TestTheLibrary:
    def test_a_rule_the_loader_refuses_is_not_saved(self, specs_root: Path) -> None:
        with pytest.raises(ValueError, match=r"person_name_required.*'name'"):
            save_spec(_builder(_REFUSED).spec)

        assert not (specs_root / "test-save-loads").exists()

    def test_a_shape_changed_in_place_that_would_not_load_is_not_saved(
        self, specs_root: Path
    ) -> None:
        builder = _builder(_LOADS)
        field = builder.spec.entities["Person"].fields[0]
        field.type = FieldType.LIST
        field.constraints = Constraints(pattern="^[A-Z]")

        with pytest.raises(ValueError, match="first_name"):
            save_spec(builder.spec)

        assert not (specs_root / "test-save-loads").exists()

    def test_a_profile_that_loads_is_saved_and_loads_back(
        self, specs_root: Path
    ) -> None:
        save_spec(_builder(_LOADS).spec)

        loaded = SpecLoader().load_profile("1.0", "test-save-loads")
        assert loaded.validation_rules[0].condition == _LOADS


def test_the_web_save_shows_the_refusal(specs_root: Path) -> None:
    client = TestClient(create_app(AppState()))
    client.post("/spec-builder/new")
    applied = client.post(
        "/spec-builder/apply-yaml", content=yaml.safe_dump(_profile(_REFUSED))
    )
    assert applied.status_code == 200, applied.text

    response = client.post("/spec-builder/save", data={})

    assert "person_name_required" in response.text
    assert not (specs_root / "test-save-loads").exists()


def test_the_mcp_save_returns_the_refusal(specs_root: Path) -> None:
    reset_mcp_state()
    try:
        server = create_server("test-save-loads")
        started = json.loads(
            asyncio.run(
                get_tool(server, "spec_import_yaml")(
                    yaml_text=yaml.safe_dump(_profile(_REFUSED))
                )
            )
        )
        out = json.loads(
            asyncio.run(get_tool(server, "spec_save")(draft=started["draft"]))
        )
    finally:
        reset_mcp_state()

    assert "person_name_required" in out.get("error", "")
    assert not (specs_root / "test-save-loads").exists()
