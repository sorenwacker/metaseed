"""No hub route waits for the hub on the event loop (#817).

``HubClient`` is a blocking ``httpx.Client`` with a 30 s timeout. Called from an
``async def`` handler, a slow or unreachable hub stalled every other request
of the web interface until the timeout. Each hub route runs its hub work in a
worker thread, as the repository import does (#391).

The hub here records, per call, whether an event loop was running in the
calling thread. Every hub route the app registers is driven, so a route added
without the worker thread fails the gate.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute

from tests.test_ui.test_hub_routes import PROFILE, _FakeHub, hub_app


class _RecordingHub:
    """A fake hub that notes, per method call, whether it ran on the loop."""

    def __init__(self, hub: _FakeHub) -> None:
        self._hub = hub
        self.calls: list[tuple[str, bool]] = []

    @property
    def url(self) -> str:
        return self._hub.url

    def __getattr__(self, name: str) -> Any:
        attribute = getattr(self._hub, name)
        if not callable(attribute):
            return attribute

        def recorded(*args: Any, **kwargs: Any) -> Any:
            try:
                asyncio.get_running_loop()
                on_loop = True
            except RuntimeError:
                on_loop = False
            self.calls.append((name, on_loop))
            return attribute(*args, **kwargs)

        return recorded


@pytest.fixture
def web(tmp_path: Path) -> Any:
    return hub_app(tmp_path)[0]


@pytest.fixture
def recording(monkeypatch, tmp_path: Path) -> _RecordingHub:
    import metaseed.ui.routes.hub as hub_routes

    hub = _FakeHub()
    wrapped = _RecordingHub(hub)
    monkeypatch.setattr(hub_routes, "hub_client_from_settings", lambda _c: wrapped)
    monkeypatch.setattr(hub_routes, "user_specs_dir", lambda: tmp_path / "specs")
    hub.datasets.append(
        {
            "id": "d1",
            "tenant_id": "t1",
            "name": "test-remote",
            "profile": "isa",
            "version": "1.0",
            "data": {"entities": []},
        }
    )
    local = tmp_path / "specs" / "test-local-profile" / "1.0" / "profile.yaml"
    local.parent.mkdir(parents=True)
    local.write_text(PROFILE)
    remote = PROFILE.replace("test-local-profile", "test-remote")
    hub.specs[("test-remote", "1.0")] = ("published", "h", remote)
    hub.specs[("test-draft", "1.0")] = ("draft", "h", remote)
    return wrapped


# (method, path) of every hub route, with the request that makes it reach the hub.
REQUESTS: dict[tuple[str, str], Callable[[Any], Any]] = {
    ("GET", "/hub/datasets/{name}/push"): lambda web: web.get(
        "/hub/datasets/test-drought/push"
    ),
    ("POST", "/hub/datasets/{name}/push"): lambda web: web.post(
        "/hub/datasets/test-drought/push"
    ),
    ("GET", "/hub/datasets/pull"): lambda web: web.get("/hub/datasets/pull"),
    ("POST", "/hub/datasets/pull/{dataset_id}"): lambda web: web.post(
        "/hub/datasets/pull/d1"
    ),
    ("GET", "/hub/profiles"): lambda web: web.get("/hub/profiles"),
    ("POST", "/hub/profiles/{name}/{version}/push"): lambda web: web.post(
        "/hub/profiles/test-local-profile/1.0/push"
    ),
    ("POST", "/hub/profiles/{name}/{version}/unpublish"): lambda web: web.post(
        "/hub/profiles/test-remote/1.0/unpublish"
    ),
    ("POST", "/hub/profiles/{name}/{version}/delete"): lambda web: web.post(
        "/hub/profiles/test-draft/1.0/delete"
    ),
    ("POST", "/hub/profiles/{name}/{version}/pull"): lambda web: web.post(
        "/hub/profiles/test-remote/1.0/pull"
    ),
}


def test_every_hub_route_is_driven_here(web) -> None:
    registered = {
        (method, route.path)
        for route in web.app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/hub/")
        for method in route.methods
    }
    assert registered == set(REQUESTS)


@pytest.mark.parametrize("route", sorted(REQUESTS), ids=" ".join)
def test_the_route_calls_the_hub_off_the_event_loop(
    web, recording: _RecordingHub, route: tuple[str, str]
) -> None:
    response = REQUESTS[route](web)
    assert response.status_code == 200
    assert recording.calls, f"{route} did not reach the hub"
    on_loop = [name for name, loop in recording.calls if loop]
    assert on_loop == [], f"{route} called {on_loop} on the event loop"
