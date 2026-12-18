"""The SEEK page answers a profile version it does not have with a message (#823).

The page loads a profile by name and version. An unknown name without a
version was reported as *Unknown profile requested.*; an unknown version made
the loader raise an error no route handled, so the downloads and checks
answered 500 and the HTMX panels stayed empty (review R081). See
docs/guides/seek-export.md (the paragraph after *Browse what will be created
first*).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import metaseed.seek.ui.routes as seek_routes
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

_UNKNOWN = {"profile": "miappe", "version": "9.9"}

#: Every SEEK page route that loads the profile the page names.
_ROUTES = [
    "/seek/model-ttl",
    "/seek/isa-templates",
    "/seek/isa-templates/check",
    "/seek/extended-metadata",
    "/seek/extended-metadata/file",
]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(AppState()), raise_server_exceptions=False)


@pytest.mark.parametrize("path", _ROUTES)
def test_an_unknown_version_is_reported_not_a_server_error(
    client: TestClient, path: str
) -> None:
    response = client.get(path, params=_UNKNOWN)

    assert response.status_code != 500, response.text
    assert "Unknown profile requested." in response.text


@pytest.mark.parametrize("path", _ROUTES)
def test_the_requested_version_is_not_echoed(client: TestClient, path: str) -> None:
    # The values are the requester's; the answer names neither.
    payload = "<script>alert(1)</script>"

    response = client.get(path, params={"profile": "miappe", "version": payload})

    assert response.status_code != 500, response.text
    assert payload not in response.text


def test_the_page_loads_a_named_profile_in_one_place() -> None:
    # A route loading a profile itself would bypass the conversion to the
    # error every route handles, and answer 500 again.
    tree = ast.parse(Path(seek_routes.__file__).read_text(encoding="utf-8"))
    loaders = sorted(
        func.name
        for func in ast.walk(tree)
        if isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef)
        and any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "load_profile"
            for node in ast.walk(func)
        )
        and func.name != "register_seek_routes"
    )
    assert loaders == ["_load_profile", "_load_profile_named"]
