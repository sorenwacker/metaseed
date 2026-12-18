"""The identifier rule is ``identifying_field`` alone (#834, review R085).

The MCP profile tools, ``profile info`` and the dataset validator each picked an
entity's identifier themselves; the validator and ``profile info`` read only a
declared one, so for an entity keyed by an inferred field a reference naming
only the entity could not resolve, and ``profile info`` showed no identifier.
"""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"

#: Modules that read the declared marker itself, not the effective identifier.
DECLARED_MARKER_READERS = {
    "specs/schema.py": "identifying_field, the rule itself",
    "specs/builder.py": "adds an identifier field only when none is declared",
    "specs/linkml.py": "writes the declared marker as LinkML's identifier slot",
}


def _picks_an_identifier(node: ast.AST) -> bool:
    return isinstance(node, ast.comprehension) and any(
        isinstance(test, ast.Attribute) and test.attr == "is_identifier"
        for test in node.ifs
    )


def test_no_module_picks_an_identifier_itself() -> None:
    picking = sorted(
        f"{path.relative_to(_SRC)}:{node.target.lineno}"  # type: ignore[attr-defined]
        for path in _SRC.rglob("*.py")
        if str(path.relative_to(_SRC)) not in DECLARED_MARKER_READERS
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if _picks_an_identifier(node)
    )
    assert picking == []


def test_profile_relationships_names_an_inferred_identifier() -> None:
    import json

    from typer.testing import CliRunner

    from metaseed.cli.app import app

    result = CliRunner().invoke(
        app,
        ["profile", "relationships", "--profile", "darwin-core", "--version", "1.0"],
    )

    assert result.exit_code == 0, result.output
    entities = json.loads(result.stdout)["entities"]
    assert entities["Occurrence"]["identifier"] == "occurrenceID"


def test_a_reference_naming_only_the_entity_resolves_an_inferred_identifier() -> None:
    from metaseed import MetaseedClient
    from metaseed.services.terms import TermRouter

    client = MetaseedClient.from_spec(
        {
            "name": "test-inferred-identifier",
            "version": "1.0",
            "root_entity": "Study",
            "entities": {
                "Study": {
                    "fields": [
                        {"name": "unique_id", "type": "string", "example": "S"},
                        {"name": "sources", "type": "list", "items": "Source"},
                        {"name": "samples", "type": "list", "items": "Sample"},
                    ]
                },
                "Source": {
                    "fields": [{"name": "name", "type": "string", "example": "P1"}]
                },
                "Sample": {
                    "fields": [
                        {"name": "label", "type": "string", "example": "L1"},
                        {
                            "name": "source",
                            "type": "string",
                            "reference": "Source",
                            "example": "P1",
                        },
                    ]
                },
            },
        }
    )
    client.load_nested(
        {
            "unique_id": "STU-1",
            "sources": [{"name": "plant-1"}],
            "samples": [{"label": "leaf-1", "source": "plant-1"}],
        },
        "Study",
    )

    result = client.validate(TermRouter(sources=[]), enabled=lambda _key: False)

    assert [(i.field, i.message) for i in result.issues] == []
