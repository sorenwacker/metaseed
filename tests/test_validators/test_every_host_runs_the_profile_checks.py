"""Every host runs the checks a plugin adds for its profile (#825).

A plugin declares its profile's checks as ``validate`` actions (PRIDE's
ProteomeXchange submission rules, the PRIDE and MetaboLights CV-term lookups).
Only ``metaseed validate <file>`` ran them; ``MetaseedClient.validate()``, and so
the Validate button, MCP ``validate_dataset`` and ``metaseed dataset validate``,
did not: a PRIDE dataset without a lab head passed all three. The last test is
the gate: no module but the one validator looks these actions up.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.examples import read_example
from metaseed.facade import ProfileFacade
from metaseed.services.terms import TermRouter
from metaseed.settings import Settings

_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"
_THE_VALIDATOR = _SRC / "api" / "validation.py"


class _Down:
    """A term source nobody can reach."""

    def get_term_sync(self, term_id: str) -> None:
        from metaseed.services.term_check import TermSourceUnavailableError

        raise TermSourceUnavailableError("term endpoint unreachable")

    def has_ontology_sync(self, ontology_id: str) -> None:
        from metaseed.services.term_check import TermSourceUnavailableError

        raise TermSourceUnavailableError("term endpoint unreachable")


def _without_a_lab_head() -> dict[str, Any]:
    """The shipped PRIDE example with only its submitter among the contacts."""
    document = read_example("pride", "2.0").document
    document["contacts"] = [
        c for c in document["contacts"] if c.get("role") == "submitter"
    ]
    return document


def _client() -> MetaseedClient:
    client = MetaseedClient("pride", "2.0")
    client.load_nested(_without_a_lab_head(), "Dataset")
    return client


def _all_but(key: str):
    return lambda candidate: candidate != key


def test_validate_applies_the_submission_rules() -> None:
    result = _client().validate(TermRouter([_Down()]))

    found = {(i.field, i.rule) for i in result.issues}
    assert ("lab_head_name", "px_structure") in found, result.issues
    assert not result.valid


def test_a_cv_term_nobody_could_look_up_is_a_warning() -> None:
    result = _client().validate(TermRouter([_Down()]))

    assert any(w.rule == "cv_compliance_not_checked" for w in result.warnings)
    assert all(i.rule != "cv_compliance_not_checked" for i in result.issues)


def test_a_disabled_plugin_runs_no_check() -> None:
    result = _client().validate(TermRouter([_Down()]), enabled=_all_but("pride"))

    assert {i.rule for i in result.issues}.isdisjoint({"px_structure"})
    assert not [w for w in result.warnings if w.rule.startswith("cv_compliance")]


@pytest.fixture
def web(tmp_path, term_sources):
    """The web interface with a PRIDE dataset without a lab head open."""
    from metaseed.session.state import AppState
    from metaseed.ui.app import create_app

    term_sources(_Down())
    state = AppState()
    state.profile, state.version = "pride", "2.0"
    state.facade = ProfileFacade("pride", "2.0")
    state.facade.load_nested(_without_a_lab_head(), "Dataset")
    app = create_app(state)
    app.state.settings = Settings(tmp_path / "settings.json")
    return app


def _button(app) -> str:
    response = TestClient(app, base_url="http://127.0.0.1").get("/api/validate")
    assert response.status_code == 200, response.text
    return response.text


def test_the_validate_button_applies_the_submission_rules(web) -> None:
    assert "lab_head_name" in _button(web)


def test_the_validate_button_runs_no_check_of_a_disabled_plugin(web) -> None:
    web.state.settings.set_adapter_enabled("pride", False)
    assert "lab_head_name" not in _button(web)


@pytest.fixture
def mcp_validate(term_sources):
    """MCP ``validate_dataset`` on a PRIDE dataset without a lab head."""
    from metaseed.agent.mcp.server import create_server, reset_mcp_state, set_mcp_state
    from metaseed.session.state import AppState

    term_sources(_Down())

    def ask() -> str:
        reset_mcp_state()
        state = AppState()
        state.profile, state.version = "pride", "2.0"
        state.facade = ProfileFacade("pride", "2.0")
        state.facade.load_nested(_without_a_lab_head(), "Dataset")
        set_mcp_state(state)
        return str(create_server()._tool_manager._tools["validate_dataset"].fn())

    yield ask
    reset_mcp_state()


def test_mcp_validate_dataset_applies_the_submission_rules(mcp_validate) -> None:
    assert "lab_head_name" in mcp_validate()


def test_mcp_validate_dataset_runs_no_check_of_a_disabled_plugin(mcp_validate) -> None:
    Settings().set_adapter_enabled("pride", False)
    assert "lab_head_name" not in mcp_validate()


def _dataset_validate() -> dict[str, Any]:
    from metaseed.cli import app
    from metaseed.cli.workspace import repository
    from metaseed.repositories.dataset_repository import DatasetData

    client = _client()
    repository().save(
        "test-without-a-lab-head",
        DatasetData(
            name="test-without-a-lab-head",
            profile="pride",
            version="2.0",
            entities=client.serialize()["entities"],
        ),
    )
    result = CliRunner().invoke(app, ["dataset", "validate", "test-without-a-lab-head"])
    return json.loads(result.stdout)


def test_dataset_validate_applies_the_submission_rules(term_sources) -> None:
    term_sources(_Down())
    report = _dataset_validate()
    assert "lab_head_name" in {i["field"] for i in report["issues"]}, report


def test_dataset_validate_runs_no_check_of_a_disabled_plugin(term_sources) -> None:
    term_sources(_Down())
    Settings().set_adapter_enabled("pride", False)
    report = _dataset_validate()
    assert "lab_head_name" not in {i["field"] for i in report["issues"]}, report


def test_validate_of_one_entity_applies_the_same_rules(tmp_path, term_sources) -> None:
    """The single-entity command, which ran them before, still does."""
    from metaseed.cli.app import app

    term_sources(_Down())
    path = tmp_path / "dataset.yaml"
    path.write_text(yaml.safe_dump(_without_a_lab_head()), encoding="utf-8")
    result = CliRunner().invoke(
        app,
        [
            "validate",
            str(path),
            "--entity",
            "Dataset",
            "--profile",
            "pride",
            "--version",
            "2.0",
        ],
    )
    assert result.exit_code != 0, result.output
    assert "lab_head_name" in result.output, result.output


def _check(path: Path):
    from metaseed.cli.app import app

    return CliRunner().invoke(
        app, ["check", str(path), "--profile", "pride", "--version", "2.0"]
    )


def test_check_of_a_document_applies_the_submission_rules(
    tmp_path, term_sources
) -> None:
    """``metaseed check`` on a document ran no plugin check (#830)."""
    term_sources(_Down())
    path = tmp_path / "dataset.yaml"
    path.write_text(yaml.safe_dump(_without_a_lab_head()), encoding="utf-8")

    result = _check(path)

    assert result.exit_code != 0, result.output
    assert "lab_head_name" in result.output, result.output


def test_check_of_a_directory_applies_the_submission_rules(
    tmp_path, term_sources
) -> None:
    term_sources(_Down())
    (tmp_path / "dataset.yaml").write_text(
        yaml.safe_dump(_without_a_lab_head()), encoding="utf-8"
    )

    result = _check(tmp_path)

    assert result.exit_code != 0, result.output
    assert "lab_head_name" in result.output, result.output


def test_check_of_a_document_runs_no_check_of_a_disabled_plugin(
    tmp_path, term_sources
) -> None:
    term_sources(_Down())
    Settings().set_adapter_enabled("pride", False)
    path = tmp_path / "dataset.yaml"
    path.write_text(yaml.safe_dump(_without_a_lab_head()), encoding="utf-8")

    result = _check(path)

    assert "lab_head_name" not in result.output, result.output


def test_every_command_that_checks_files_runs_the_plugin_checks() -> None:
    """Gate: a command reading files through DatasetValidator also runs the plugin checks."""
    offenders = []
    for path in sorted((_SRC / "cli").rglob("*.py")):
        calls = {
            getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.Call)
        }
        if calls & {"validate_file", "validate_directory"} and (
            "document_check_findings" not in calls
        ):
            offenders.append(str(path.relative_to(_SRC.parent)))
    assert offenders == []


def _validate_action_lookups(path: Path) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if name != "actions_for_profile":
            continue
        kinds = [
            kw.value.value
            for kw in node.keywords
            if kw.arg == "kind" and isinstance(kw.value, ast.Constant)
        ]
        if kinds == ["validate"]:
            found.append(f"{path.relative_to(_SRC.parent)}:{node.lineno}")
    return found


def test_only_the_one_validator_looks_the_checks_up() -> None:
    """Gate: a host running the checks itself is how they ran in one host only."""
    offenders = [
        hit
        for path in sorted(_SRC.rglob("*.py"))
        if path != _THE_VALIDATOR
        for hit in _validate_action_lookups(path)
    ]
    assert offenders == [], "\n".join(offenders)


@pytest.mark.parametrize(("profile", "version"), [("pride", "1.0"), ("pride", "2.0")])
def test_a_shipped_example_passes_its_plugin_checks(profile, version) -> None:
    """Validate now runs them, so an example failing them would load invalid."""
    from metaseed.api.validation import profile_check_findings

    example = read_example(profile, version)
    client = MetaseedClient(profile, version)
    client.load_nested(example.document, example.root_entity)

    findings = profile_check_findings(
        client, enabled=None, service=TermRouter([_Down()])
    )
    assert [f for f in findings if f.blocks] == []
