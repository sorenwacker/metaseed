"""A disabled adapter contributes no import, export or check in any host (#798).

The switch is ``Settings.adapter_enabled`` (``metaseed plugin disable``, the
Plugins page toggle). The adapter lookup takes it as ``enabled``; every host
passes its own. The last test is the gate: a call to the lookup in ``metaseed``
that leaves ``enabled`` out would offer a disabled adapter again.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from metaseed import adapters
from metaseed.settings import Settings

_LOOKUP = {
    "actions_for_profile",
    "import_action_for_profile",
    "importable_profiles",
    "fetch_record",
}
_SRC = Path(__file__).resolve().parents[1] / "src" / "metaseed"


def _all_but(key: str):
    return lambda candidate: candidate != key


def test_the_lookup_leaves_out_a_disabled_adapters_actions() -> None:
    offered = {
        action.key
        for action in adapters.actions_for_profile(
            "pride", kind="export", enabled=_all_but("pride")
        )
    }
    assert offered == {"dcat-turtle", "dcat-jsonld"}


def test_a_disabled_importer_is_not_importable() -> None:
    profiles = adapters.importable_profiles(enabled=_all_but("pride"))
    assert "pride" not in profiles
    assert "ena" in profiles
    assert (
        adapters.import_action_for_profile("pride", enabled=_all_but("pride")) is None
    )


def test_a_disabled_importer_fetches_nothing() -> None:
    with (
        patch("metaseed.pride.import_accession") as fetch,
        pytest.raises(
            adapters.NoImporterError, match="No importer for profile 'pride'"
        ),
    ):
        adapters.fetch_record("pride", "PXD000001", enabled=_all_but("pride"))
    fetch.assert_not_called()


@pytest.fixture
def ui(tmp_path):
    from metaseed.session.state import AppState
    from metaseed.ui.app import create_app

    app = create_app(AppState())
    app.state.settings = Settings(tmp_path / "settings.json")
    app.state.settings.set_adapter_enabled("ena", False)
    return TestClient(app, follow_redirects=True)


def test_the_web_interface_offers_no_export_of_a_disabled_adapter(ui) -> None:
    page = ui.post("/load-example/ena/1.0")
    assert page.status_code == 200
    assert 'data-testid="btn-export-ena"' not in page.text
    assert 'data-testid="btn-export-dcat-turtle"' in page.text
    assert ui.get("/export/adapter/ena").status_code == 404


def test_the_new_dataset_screen_offers_no_import_of_a_disabled_adapter(ui) -> None:
    response = ui.post(
        "/import/new/record", data={"key": "ena-import", "value": "PRJEB1234"}
    )
    assert response.status_code == 404


def test_the_command_line_refuses_a_disabled_adapters_export() -> None:
    from metaseed.cli import app

    runner = CliRunner()
    created = runner.invoke(
        app,
        [
            "dataset",
            "create",
            "test-disabled-export",
            "--profile",
            "isa",
            "--version",
            "1.0",
        ],
    )
    assert created.exit_code == 0, created.output
    Settings().set_adapter_enabled("dcat", False)

    result = runner.invoke(
        app, ["dataset", "export", "test-disabled-export", "--format", "dcat-turtle"]
    )

    assert result.exit_code == 2, result.output
    assert "not an export this profile offers" in result.output


def test_the_mcp_import_refuses_a_disabled_importer(tmp_path) -> None:
    from metaseed.agent.mcp import server as srv
    from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
    from metaseed.session.dataset_manager import DatasetManagerFactory
    from metaseed.session.state import AppState

    from .test_agent.helpers import get_tool

    Settings().set_adapter_enabled("pride", False)
    srv.set_mcp_state(AppState(profile="miappe", version="1.2"))
    context = srv.get_context()
    assert context is not None
    context.dataset_factory = DatasetManagerFactory(
        sync_repo=FilesystemDatasetRepository(datasets_dir=tmp_path)
    )
    tool = get_tool(srv.create_server(), "import_from_database")

    with patch("metaseed.pride.import_accession") as fetch:
        data = json.loads(
            tool(profile="pride", accession="PXD000001", name="test-imported")
        )

    fetch.assert_not_called()
    assert "No importer for profile 'pride'" in data["error"]
    assert "pride" not in data["available"]


def _lookups_without_the_switch(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name in _LOOKUP and not any(kw.arg == "enabled" for kw in node.keywords):
            found.append(f"{path.relative_to(_SRC.parent)}:{node.lineno} {name}")
    return found


def test_every_lookup_in_metaseed_passes_the_enable_switch() -> None:
    """Gate: a host that leaves ``enabled`` out offers a disabled adapter."""
    offenders = [
        hit
        for path in sorted(_SRC.rglob("*.py"))
        for hit in _lookups_without_the_switch(path)
    ]
    assert offenders == [], "\n".join(offenders)
