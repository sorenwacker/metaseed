"""The web interface answers only requests addressed to it, from its own pages.

It has no sign-in and acts with the hub token and SEEK key in the user's
settings. Without these checks a web page open in another tab could post the
Settings form to ``127.0.0.1:8080``, point the hub adapter at its own server
and press *Check connection*, which sends the stored token there
(docs/api/cli.md, *ui*).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from metaseed.settings import Settings
from metaseed.ui.app import create_app

FOREIGN = "https://attacker.example"
HUB_FORM = {"url": f"{FOREIGN}/hub", "token": ""}


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    settings = Settings(tmp_path / "settings.json")
    settings.set_adapter_config(
        "hub", {"url": "https://hub.example.org", "token": "msh_x"}
    )
    app = create_app()
    app.state.settings = settings
    return TestClient(app)


def _hub_url(client: TestClient) -> str | None:
    return client.app.state.settings.get_adapter_config("hub").get("url")


def test_a_form_posted_from_another_site_is_refused(client: TestClient) -> None:
    response = client.post(
        "/settings/adapters/hub/config", data=HUB_FORM, headers={"Origin": FOREIGN}
    )

    assert response.status_code == 403
    assert _hub_url(client) == "https://hub.example.org"


def test_a_form_posted_from_its_own_page_is_accepted(client: TestClient) -> None:
    response = client.post(
        "/settings/adapters/hub/config",
        data=HUB_FORM,
        headers={"Origin": "http://testserver"},
    )

    assert response.status_code == 200
    assert _hub_url(client) == f"{FOREIGN}/hub"


def test_a_page_without_an_origin_of_its_own_is_refused(client: TestClient) -> None:
    # Sandboxed frames and local files send the literal origin "null".
    response = client.post(
        "/settings/adapters/hub/config", data=HUB_FORM, headers={"Origin": "null"}
    )

    assert response.status_code == 403


def test_a_request_for_another_host_name_is_refused(client: TestClient) -> None:
    response = client.get("/settings", headers={"Host": "attacker.example"})

    assert response.status_code == 400


@pytest.mark.parametrize("host", ["127.0.0.1:8080", "localhost:8080", "[::1]:8080"])
def test_the_loopback_names_are_answered(client: TestClient, host: str) -> None:
    response = client.get("/settings", headers={"Host": host})

    assert response.status_code == 200


def test_the_live_update_connection_refuses_another_site(client: TestClient) -> None:
    # Refused at the handshake: entering the connection raises. An accepted
    # connection would enter and leave cleanly, and the raises check fails.
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/ws", headers={"Origin": FOREIGN}),
    ):
        pass


def test_the_bound_address_is_one_of_its_names(monkeypatch) -> None:
    import uvicorn

    from metaseed.ui import app as ui_app

    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: None)
    monkeypatch.setenv("METASEED_UI_ALLOWED_HOSTS", "")

    ui_app.run_ui(host="192.0.2.10", port=8080)

    client = TestClient(ui_app.create_app())
    assert (
        client.get("/settings", headers={"Host": "192.0.2.10:8080"}).status_code == 200
    )
