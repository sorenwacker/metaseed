"""The core surfaces a plugin adds to without the core naming it (ADR 007, step 3).

SEEK shipped inside the core because the web app registered its routes, the Spec
Builder called its warnings and the schema read its roles by importing it. Each
is now an extension point any plugin uses; these tests prove each with a plugin
of their own, announced through the registry's entry-point seam.
"""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from metaseed import adapters

_TEMPLATES = Path(__file__).parent / "fixtures" / "plugin_templates"


def register_demo_routes(app: FastAPI, templates, get_state, *, base_url: str) -> None:
    """Add one page rendered from the plugin's own template directory."""

    @app.get("/demo-plugin", response_class=HTMLResponse)
    async def demo_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "demo_plugin/page.html", {})


def demo_spec_warnings(profile) -> list[str]:
    """One advisory naming the profile, so the test can find it."""
    return [f"demo plugin looked at {profile.name}"]


DEMO = adapters.Plugin(
    name="demo",
    adapters=(
        adapters.AdapterInfo(
            key="demo",
            name="Demo",
            description="A plugin the tests inject.",
            direction="export",
            extra="demo",
            requires=("json",),
            routes_ref=f"{__name__}:register_demo_routes",
            spec_warnings_ref=f"{__name__}:demo_spec_warnings",
        ),
    ),
    templates_dir=_TEMPLATES,
)


@pytest.fixture
def announced(monkeypatch: pytest.MonkeyPatch):
    point = importlib.metadata.EntryPoint(
        "demo", f"{__name__}:DEMO", "metaseed.plugins"
    )
    monkeypatch.setattr(adapters, "_entry_points", lambda: [point])
    adapters.reload()
    yield
    monkeypatch.undo()
    adapters.reload()


def test_a_plugin_adds_pages_to_the_web_ui(announced, tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.settings import Settings
    from metaseed.ui.app import create_app

    app = create_app(AppState(profile="isa", version="1.0"))
    app.state.settings = Settings(tmp_path / "settings.json")

    response = TestClient(app).get("/demo-plugin")

    assert response.status_code == 200
    assert "demo plugin page" in response.text


def test_a_plugin_adds_warnings_to_the_spec_builder(announced) -> None:
    from metaseed.specs.builder import SpecBuilder

    builder = SpecBuilder.empty("test-demo", "1.0.0")

    assert "demo plugin looked at test-demo" in builder.warnings()


def test_the_schema_owns_the_seek_roles() -> None:
    from metaseed.specs import schema

    assert "Study" in schema.SEEK_ROLES
    assert "Assay" in schema.SEEK_ROLES


def test_the_seek_adapter_reaches_the_core_only_through_extension_points() -> None:
    seek = next(a for a in adapters.ADAPTERS if a.key == "seek")

    assert seek.requires == ("httpx", "rdflib", "metaseed.seek")
    assert seek.commands_ref == "metaseed.seek.cli:app"
    assert seek.routes_ref == "metaseed.seek.ui.routes:register_seek_routes"
    assert (
        seek.spec_warnings_ref == "metaseed.seek.template_rules:seek_template_warnings"
    )
