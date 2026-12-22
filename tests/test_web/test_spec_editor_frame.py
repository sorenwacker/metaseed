"""The Spec Builder's page frame is metaseed's, filled by a host's page (ADR 012).

metaseed-hub kept its own copy of the frame around metaseed's editor, and the
copy's script left out the editor functions the entity panel calls, so Apply
and Delete Entity saved nothing in the hub (hub #429). metaseed's own preview
called a function only the hub's copy defined. These tests render the frame as
a host mounted under another root path renders it, and check that every
address comes from the context and every inline handler names a function the
frame's scripts define.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from jinja2 import ChoiceLoader, DictLoader, Environment, FileSystemLoader

from metaseed.session.spec_builder import SpecBuilderState
from metaseed.specs.schema import EntityDefSpec, FieldSpec, FieldType, ProfileSpec
from metaseed.ui_assets import STATIC_DIR, TEMPLATES_DIR
from metaseed.web.spec_editor import page_context
from metaseed.web.spec_editor.diagram import diagram_entities

PREFIX = "/spec-builder/{draft_id}"
ROOT = "/x"
EDITOR = "/x/spec-builder/d1"
STATIC = "/x/static"

_HOST_PAGE = """
{% from "spec_builder/frame.html" import editor_frame, editor_scripts %}
{% set top %}<div id="test-host-top">top</div>{% endset %}
{% set tabs %}<button class="sidebar-tab" data-tab="test-host">Host</button>{% endset %}
{% set panels %}<div id="tab-test-host" class="sidebar-tab-content">panel</div>{% endset %}
{% set actions %}<button id="test-host-action">Act</button>{% endset %}
<html><body>
{{ editor_frame(spec, editor_url, template_source, sidebar_top=top, tabs=tabs,
                panels=panels, actions=actions) }}
{{ editor_scripts(diagram, root_entity=spec.root_entity, field_types=field_types,
                  editor_url=editor_url, static_url=static_url) }}
</body></html>
"""


def _spec() -> ProfileSpec:
    return ProfileSpec(
        name="test-frame",
        version="1.0",
        root_entity="Study",
        entities={
            "Study": EntityDefSpec(
                description="a study",
                fields=[
                    FieldSpec(name="title", type=FieldType.STRING),
                    FieldSpec(name="samples", type=FieldType.LIST, items="Sample"),
                ],
            ),
            "Sample": EntityDefSpec(
                description="a sample",
                fields=[FieldSpec(name="code", type=FieldType.STRING)],
            ),
        },
    )


def _host() -> tuple[TestClient, dict[str, Any]]:
    """A host mounted at ``/x`` whose page renders the frame; and its last context."""
    environment = Environment(
        loader=ChoiceLoader(
            [
                DictLoader({"host.html": _HOST_PAGE}),
                FileSystemLoader(str(TEMPLATES_DIR)),
            ]
        ),
        autoescape=True,
    )
    seen: dict[str, Any] = {}
    page = FastAPI()

    @page.get(PREFIX)
    async def draft_page(request: Request) -> HTMLResponse:
        context = page_context(
            request,
            PREFIX,
            SpecBuilderState(spec=_spec(), template_source=("miappe", "1.2")),
            static_url=request.scope["root_path"] + "/static",
        )
        seen.update(context)
        return HTMLResponse(environment.get_template("host.html").render(**context))

    host = FastAPI()
    host.mount(ROOT, page)
    return TestClient(host), seen


class _Tags(HTMLParser):
    """Every start tag of a page, with its attributes."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, {k: v or "" for k, v in attrs}))


def _tags(html: str) -> list[tuple[str, dict[str, str]]]:
    parser = _Tags()
    parser.feed(html)
    return parser.tags


def _page() -> tuple[str, dict[str, Any]]:
    client, seen = _host()
    response = client.get(f"{EDITOR}")
    assert response.status_code == 200
    return response.text, seen


# --- the context ----------------------------------------------------------------


def test_the_context_addresses_the_mounted_editor() -> None:
    _html, context = _page()

    assert context["editor_url"] == EDITOR
    assert context["static_url"] == STATIC
    assert context["template_source"] == ("miappe", "1.2")
    assert context["field_types"] == [t.value for t in FieldType]


def test_the_context_s_diagram_is_what_the_refresh_route_returns() -> None:
    _html, context = _page()

    assert context["diagram"] == diagram_entities(_spec())


# --- the frame ------------------------------------------------------------------

_ADDRESSES = ("href", "src", "action", "hx-get", "hx-post", "hx-put", "hx-delete")


def test_every_address_comes_from_the_context() -> None:
    html, _context = _page()

    addresses = [
        (tag, name, value)
        for tag, attributes in _tags(html)
        for name, value in attributes.items()
        if name in _ADDRESSES and value and not value.startswith("#")
    ]

    assert addresses, "the frame links nothing"
    stray = [a for a in addresses if not a[2].startswith((EDITOR + "/", STATIC + "/"))]
    assert stray == [], f"addresses not under the editor or the static files: {stray}"


def test_the_panels_load_from_the_editor() -> None:
    html, _context = _page()
    loads = {
        a["id"]: a["hx-get"] for _t, a in _tags(html) if "hx-get" in a and "id" in a
    }

    assert loads["profile-metadata-panel"] == f"{EDITOR}/profile-metadata"
    assert loads["validation-rules-panel"] == f"{EDITOR}/validation-rules"
    assert loads["notes-panel-content"] == f"{EDITOR}/notes"


def test_the_host_s_parts_are_placed_in_the_frame() -> None:
    html, _context = _page()

    sidebar = html[
        html.index('class="erd-sidebar"') : html.index("erd-canvas-container")
    ]
    assert '<div id="test-host-top">' in sidebar
    assert html.index('data-tab="notes"') < html.index('data-tab="test-host"')
    assert 'id="tab-test-host"' in sidebar
    toolbar = html[html.index("spec-actions") : html.index('id="erd-canvas"')]
    assert 'id="test-host-action"' in toolbar
    assert "Cloned from miappe v1.2" in html


def test_new_entity_opens_the_dialog_when_clicked() -> None:
    html, _context = _page()

    [toolbox] = [
        a for _t, a in _tags(html) if "dragNewEntity" in a.get("ondragstart", "")
    ]
    assert toolbox.get("onclick") == "showAddEntityModal()"


# --- the scripts ----------------------------------------------------------------


def test_the_scripts_address_the_editor_from_the_context() -> None:
    html, _context = _page()

    assert re.search(r"const EDITOR_URL = \"" + re.escape(EDITOR) + '";', html)
    sources = [a["src"] for t, a in _tags(html) if t == "script" and "src" in a]
    names = [Path(s.split("?")[0]).name for s in sources]
    assert names.index("spec-builder-core.js") < names.index("spec-builder.js")
    assert all(s.startswith(STATIC + "/") for s in sources)


_DEFINED_BY_THE_BROWSER = {
    "confirm",
    "alert",
    "encodeURIComponent",
    "setTimeout",
    "Number",
    "return",
}
_OWN_FUNCTION = re.compile(r"function (\w+)\s*\(")
_CALL = re.compile(r"(?<![.\w])([A-Za-z_]\w*)\s*\(")
_HANDLER = re.compile(r'\son[a-z]+="([^"]*)"')


def _defined_functions() -> set[str]:
    """What the frame's scripts define: the core's API, erd-common's and the
    wiring's top-level functions."""
    js = Path(STATIC_DIR) / "js"
    core = (js / "spec-builder-core.js").read_text(encoding="utf-8")
    api = core[core.rindex("        return {") :]
    names = set(re.findall(r"^\s+(\w+),?$", api, re.MULTILINE))
    for script in ("erd-common.js", "spec-builder.js", "escape.js", "post-links.js"):
        source = (js / script).read_text(encoding="utf-8")
        names |= set(re.findall(r"^function (\w+)\(", source, re.MULTILINE))
        names |= set(re.findall(r"^window\.(\w+) =", source, re.MULTILINE))
    return names


def _editor_templates() -> list[Path]:
    root = Path(TEMPLATES_DIR) / "spec_builder"
    return [
        root / "frame.html",
        root / "base.html",
        *sorted((root / "partials").glob("*.html")),
    ]


@pytest.mark.parametrize("template", _editor_templates(), ids=lambda p: p.name)
def test_every_inline_handler_calls_a_function_the_scripts_define(
    template: Path,
) -> None:
    """A partial may define its own functions in a script it carries; anything
    else an inline handler calls must come from the scripts the frame loads."""
    text = template.read_text(encoding="utf-8")
    defined = _defined_functions() | set(_OWN_FUNCTION.findall(text))
    calls = {
        name for handler in _HANDLER.findall(text) for name in _CALL.findall(handler)
    }

    assert calls - defined - _DEFINED_BY_THE_BROWSER == set(), (
        f"{template.name} calls functions no script of the frame defines"
    )


_LITERAL_ADDRESS = re.compile(
    r'\s(?:href|src|action|hx-[a-z]+)="/(?:spec-builder|static)\b'
)


@pytest.mark.parametrize(
    "template",
    sorted((Path(TEMPLATES_DIR) / "spec_builder").rglob("*.html")),
    ids=lambda p: str(p.relative_to(Path(TEMPLATES_DIR))),
)
def test_no_builder_template_names_the_mount_itself(template: Path) -> None:
    lines = [
        number
        for number, line in enumerate(
            template.read_text(encoding="utf-8").splitlines(), 1
        )
        if _LITERAL_ADDRESS.search(line)
    ]

    assert lines == [], (
        f"{template.name} names /spec-builder or /static on lines {lines}"
    )
