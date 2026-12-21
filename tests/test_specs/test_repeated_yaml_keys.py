"""A profile document that names a key twice is refused, not read last-value-wins (#501).

PyYAML's ``safe_load`` keeps the last of two equal mapping keys and says
nothing. A hand edit that added ``isa_tag: input`` below ``isa_tag: protocol``
loaded as ``input`` and produced a SEEK template SEEK refused, with nothing
pointing at the YAML. Every entry point that reads a profile or specification
document goes through one parser that refuses the repeat and names the key and
its lines; each interface hands that message to the person who wrote the file.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

import metaseed.specs.loader as loader_module
from metaseed.agent.mcp.server import create_server, reset_mcp_state
from metaseed.cli import app as cli_app
from metaseed.cli.migrate_specs import Outcome, migrate_spec_versions
from metaseed.cli.output import ExitCode
from metaseed.engine.entity_graph import EntityGraph
from metaseed.hub.profiles import ProfileRef, UnreadableProfileError, local_hash
from metaseed.session.state import AppState
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.linkml import to_linkml_yaml
from metaseed.specs.loader import SpecLoader, SpecLoadError
from metaseed.specs.schema import ProfileSpec
from metaseed.specs.spec_yaml import SpecYamlLoader, load_spec_yaml
from metaseed.ui.app import create_app
from tests.test_agent.helpers import get_tool

# A field whose description is written twice: the first on line 11, the
# repeat on line 12. Valid either way, so the repeat is the only fault.
PROFILE = """\
version: "1.0"
name: test-repeated-key
display_name: Test Repeated Key
root_entity: Study
entities:
  Study:
    description: A study.
    fields:
      - name: identifier
        type: string
        description: The first description.
        description: The second description.
        required: true
        example: S1
"""

UNIQUE_PROFILE = PROFILE.replace("        description: The second description.\n", "")

REPEAT_NAMED = "repeated key 'description' (first on line 11)"


def _install(root: Path, filename: str, text: str) -> Path:
    path = root / "test-repeated-key" / "1.0" / filename
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def specs_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A private user specs directory the loader reads."""
    monkeypatch.setattr(loader_module, "get_user_specs_dir", lambda: tmp_path)
    return tmp_path


class TestTheParser:
    def test_a_repeated_key_is_refused_naming_the_key_and_both_lines(self) -> None:
        with pytest.raises(yaml.YAMLError) as raised:
            load_spec_yaml(PROFILE)

        message = str(raised.value)
        assert REPEAT_NAMED in message
        assert "line 12" in message

    def test_a_key_beside_a_merge_overrides_it_as_yaml_defines(self) -> None:
        document = load_spec_yaml(
            "base: &base {type: string, required: false}\n"
            "field: {<<: *base, required: true}\n"
        )

        assert document["field"] == {"type": "string", "required": True}

    @pytest.mark.skipif(
        not yaml.__with_libyaml__, reason="PyYAML built without libyaml"
    )
    def test_the_libyaml_parser_still_does_the_parsing(self) -> None:
        assert issubclass(SpecYamlLoader, yaml.CSafeLoader)


class TestTheSpecLoader:
    def test_a_profile_yaml_with_a_repeated_key_fails_to_load(
        self, specs_dir: Path
    ) -> None:
        path = _install(specs_dir, "profile.yaml", PROFILE)

        with pytest.raises(SpecLoadError) as raised:
            SpecLoader().load_profile("1.0", "test-repeated-key")

        assert str(path) in str(raised.value)
        assert REPEAT_NAMED in str(raised.value)

    def test_a_linkml_profile_with_a_repeated_key_fails_to_load(
        self, specs_dir: Path
    ) -> None:
        schema = to_linkml_yaml(
            ProfileSpec.model_validate(yaml.safe_load(UNIQUE_PROFILE))
        )
        assert schema.startswith("id: ")
        repeated = schema.replace("id: ", "id: urn:example.org:other\nid: ", 1)
        _install(specs_dir, "profile.linkml.yaml", repeated)

        with pytest.raises(SpecLoadError) as raised:
            SpecLoader().load_profile("1.0", "test-repeated-key")

        assert "repeated key 'id' (first on line 1)" in str(raised.value)

    def test_an_entity_spec_with_a_repeated_key_fails_to_load(self) -> None:
        with pytest.raises(SpecLoadError, match="repeated key 'name'"):
            SpecLoader().load_from_string(
                'name: Study\nname: Assay\nversion: "1.0"\nfields: []\n'
            )

    def test_entity_graph_from_yaml_refuses_a_repeated_key(
        self, tmp_path: Path
    ) -> None:
        path = tmp_path / "profile.yaml"
        path.write_text(PROFILE, encoding="utf-8")

        # Read as the loader reads a profile (#748), so refused as it refuses.
        with pytest.raises(SpecLoadError, match=r"repeated key 'description'"):
            EntityGraph.from_yaml(path)

    def test_the_hub_hash_of_a_local_profile_refuses_a_repeated_key(
        self, tmp_path: Path
    ) -> None:
        _install(tmp_path, "profile.yaml", PROFILE)

        with pytest.raises(UnreadableProfileError, match=r"repeated key 'description'"):
            local_hash(tmp_path, ProfileRef("test-repeated-key", "1.0"))

    def test_migrate_specs_reports_a_repeated_key_as_unreadable(
        self, tmp_path: Path
    ) -> None:
        _install(tmp_path, "profile.yaml", PROFILE)

        [migration] = migrate_spec_versions(dry_run=True, dirs=[tmp_path])

        assert migration.outcome is Outcome.ERROR
        assert REPEAT_NAMED in migration.reason


class TestEveryInterfaceShowsTheError:
    def test_the_spec_builder_refuses_the_document(self) -> None:
        with pytest.raises(ValueError, match=r"repeated key 'description'"):
            SpecBuilder.from_yaml(PROFILE)

    def test_the_spec_builder_import_shows_the_message(self) -> None:
        client = TestClient(create_app(AppState()))

        response = client.post(
            "/spec-builder/import",
            files={"file": ("test-repeated.yaml", PROFILE, "application/x-yaml")},
            follow_redirects=False,
        )

        assert response.status_code == 400
        assert REPEAT_NAMED in response.json()["detail"]

    def test_the_spec_builder_yaml_editor_shows_the_message(self) -> None:
        client = TestClient(create_app(AppState()))
        client.post("/spec-builder/new")

        response = client.post("/spec-builder/apply-yaml", content=PROFILE)

        assert response.status_code == 400
        assert REPEAT_NAMED in response.json()["detail"]

    def test_spec_import_on_the_command_line_exits_with_the_message(
        self, tmp_path: Path
    ) -> None:
        source = tmp_path / "test-repeated.yaml"
        source.write_text(PROFILE, encoding="utf-8")
        draft = tmp_path / "draft.yaml"

        result = CliRunner().invoke(
            cli_app, ["spec", "import", str(draft), str(source)]
        )

        assert result.exit_code == ExitCode.INPUT_ERROR
        assert REPEAT_NAMED in " ".join(result.output.split())
        assert not draft.exists()

    def test_the_mcp_tool_returns_the_message(self) -> None:
        reset_mcp_state()
        try:
            server = create_server("test-repeated-key")
            result = json.loads(
                asyncio.run(get_tool(server, "spec_import_yaml")(yaml_text=PROFILE))
            )
        finally:
            reset_mcp_state()

        assert REPEAT_NAMED in result["error"]
