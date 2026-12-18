"""The Spec Builder opens a spec through the persistence it was given (#836, R098).

It listed specs through the injected ``SpecPersistence`` but opened them, and
read their notes, from the filesystem: a store other than the filesystem listed
specs the builder could not open.
"""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.specs.schema import ProfileSpec
from metaseed.ui.app import create_app
from metaseed.ui.spec_filesystem import FilesystemSpecPersistence


class _Elsewhere(FilesystemSpecPersistence):
    """A store holding one spec the filesystem does not have."""

    async def load_template(self, profile: str, version: str) -> ProfileSpec:
        if (profile, version) != ("test-elsewhere", "1.0"):
            raise FileNotFoundError(f"{profile} {version}")
        return ProfileSpec.model_validate(
            {
                "name": "test-elsewhere",
                "version": "1.0",
                "root_entity": "Study",
                "entities": {
                    "Study": {
                        "fields": [
                            {"name": "unique_id", "type": "string", "example": "S"}
                        ]
                    }
                },
            }
        )

    async def load_notes(self, profile: str, version: str) -> str | None:
        return "test notes kept elsewhere"

    async def list_user_specs(self) -> list[dict[str, Any]]:
        return [{"name": "test-elsewhere", "version": "1.0"}]


def test_a_spec_the_store_holds_opens_with_its_notes() -> None:
    state = AppState()
    client = TestClient(create_app(state, spec_persistence=_Elsewhere()))

    response = client.post("/spec-builder/clone/test-elsewhere/1.0")

    assert response.status_code == 200, response.text
    assert "test notes kept elsewhere" in client.get("/spec-builder/notes").text


def test_the_spec_builder_routes_read_no_spec_file_themselves() -> None:
    import ast
    from pathlib import Path

    import metaseed.ui.spec_builder as package

    readers = {"SpecLoader", "find_profile_file", "from_template", "read_text"}
    found = sorted(
        f"{path.name}:{node.lineno}"
        for path in Path(package.__file__).parent.glob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if (isinstance(node, ast.Name) and node.id in readers)
        or (isinstance(node, ast.Attribute) and node.attr in readers)
    )
    assert found == []
