"""The CLI and the MCP emit one entity template (finding 15).

``metaseed template`` and the MCP ``get_entity_template`` each built a template
from their own placeholder table, and ``get_example_dataset`` had a third:
a required date was ``2024-01-01`` in one and ``YYYY-MM-DD`` (which no date
field accepts) in another, a required text ``<title>`` or ``<required>``, a
required URI ``null`` or ``https://example.com``. The CLI's YAML wrote each
optional field as a key named ``# field`` - a real key, quoted by the YAML
writer, not a comment - and its JSON left them out.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from metaseed.agent.mcp.server import create_server
from metaseed.cli import app
from metaseed.specs.loader import SpecLoader

PROFILE, VERSION = "miappe", "1.2"
runner = CliRunner()


def _entities() -> list[str]:
    return list(SpecLoader().load_profile(VERSION, PROFILE).entities)


def _cli(entity: str, fmt: str) -> dict:
    result = runner.invoke(
        app, ["template", entity, "-p", PROFILE, "-v", VERSION, "-f", fmt]
    )
    assert result.exit_code == 0, result.output
    return yaml.safe_load(result.output) if fmt == "yaml" else json.loads(result.output)


def _mcp(entity: str) -> dict:
    tool = create_server()._tool_manager._tools["get_entity_template"].fn
    return json.loads(tool(entity_type=entity, profile=PROFILE, version=VERSION))[
        "template"
    ]


@pytest.mark.parametrize("entity", _entities())
def test_the_cli_and_the_mcp_emit_one_template(entity: str) -> None:
    assert _cli(entity, "yaml") == _cli(entity, "json") == _mcp(entity)


def test_every_key_of_a_template_is_a_field() -> None:
    spec = SpecLoader().load_profile(VERSION, PROFILE)
    for entity in _entities():
        names = {f.name for f in spec.entities[entity].fields}
        assert set(_cli(entity, "yaml")) == names, entity


def test_a_required_date_is_a_date() -> None:
    from metaseed.specs.schema import FieldSpec, FieldType
    from metaseed.specs.templates import entity_template

    template = entity_template(
        [FieldSpec(name="on", type=FieldType.DATE, required=True)]
    )
    assert template == {"on": "2024-01-01"}


def test_placeholders_are_defined_in_one_place() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "metaseed"
    offenders = [
        str(path.relative_to(root))
        for path in sorted(root.rglob("*.py"))
        if '"2024-01-01' in path.read_text() or '"YYYY-MM-DD' in path.read_text()
    ]
    assert offenders == ["specs/templates.py"]
