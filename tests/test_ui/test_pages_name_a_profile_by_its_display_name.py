"""A page names a profile by its display name, as **+ New Dataset** does (261231).

The dataset cards, the dataset toolbar and the FAIRDOM-SEEK page printed the
profile's code name, so a profile named *Pot trial* in the Spec Builder read
``pot-trial`` everywhere else (found walking the SEEK tutorial). See
docs/architecture/ui-helpers.md, *Naming a profile*.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.web.standards import profile_display_name

_ROOT = Path(__file__).resolve().parents[2]
_TEMPLATE_DIRS = [
    _ROOT / "src/metaseed/ui/templates",
    *_ROOT.glob("packages/*/src/metaseed/*/ui/templates"),
]
#: The Spec Builder's pages, whose Name field holds the code name.
_KEEPS_THE_CODE_NAME = "spec_builder"

_PRINTED = re.compile(r"\{\{-?\s*((?:\w+\.)*(?:current_)?profile)\s*-?\}\}")


def _text(page: str, css_class: str) -> str:
    found = re.search(rf'class="{css_class}"[^>]*>(.*?)<', page, re.DOTALL)
    assert found, f"no {css_class} on the page"
    return " ".join(html.unescape(found.group(1)).split())


def _bare_names(source: str) -> list[str]:
    """The profile code names ``source`` prints as text, outside any tag."""
    source = re.sub(r"\{#.*?#\}", "", source, flags=re.DOTALL)
    # Any case, and an end tag with attributes, as a browser reads them.
    source = re.sub(
        r"<script\b.*?</script[^>]*>", "", source, flags=re.DOTALL | re.IGNORECASE
    )
    printed = []
    for match in _PRINTED.finditer(source):
        before = source[: match.start()]
        if before.rfind("<") < before.rfind(">") or "<" not in before:
            printed.append(match.group(1))
    return printed


@pytest.fixture
def client() -> TestClient:
    client = TestClient(create_app(AppState()), follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    return client


def test_the_dataset_card_names_the_profile(client: TestClient) -> None:
    page = client.get("/").text

    assert _text(page, "dataset-card-profile") == "MIAPPE 1.2"


def test_the_dataset_toolbar_names_the_profile(client: TestClient) -> None:
    page = client.get("/").text
    name = re.search(r'href="/dataset/([^"/]+)/edit"', page)
    assert name

    bar = client.get(f"/dataset/{name.group(1)}/edit").text

    assert _text(bar, "entity-overview-meta").startswith("MIAPPE 1.2 - ")


def test_a_profile_this_installation_lacks_keeps_its_name() -> None:
    assert profile_display_name("test-not-installed", "1.0") == "test-not-installed"
    assert (
        profile_display_name("seek-ready-template", "9.9")
        == "SEEK-ready template (ISA)"
    )


def test_no_template_prints_a_profile_s_code_name() -> None:
    offenders = [
        f"{path.relative_to(_ROOT)}: {name}"
        for folder in _TEMPLATE_DIRS
        for path in sorted(folder.rglob("*.html"))
        if _KEEPS_THE_CODE_NAME not in path.parts
        for name in _bare_names(path.read_text(encoding="utf-8"))
    ]

    assert offenders == [], (
        "name the profile with profile_display_name(): " + ", ".join(offenders)
    )


def test_the_scan_tells_text_from_attributes() -> None:
    source = (
        '<option value="{{ profile }}">{{ profile_display_name(profile) }}</option>'
        "{# {{ profile }} #}<span>{{ ds.profile }} {{ ds.version }}</span>"
        "<script>const p = {{ profile }};</script>"
    )

    assert _bare_names(source) == ["ds.profile"]
