"""The dataset toolbar links the page of a plugin that is set up.

The FAIRDOM-SEEK page, where an open dataset is pushed to SEEK, was reachable
only through the Plugins page: nothing on the dataset said it could be sent
anywhere. A plugin that declares a page (``AdapterInfo.action_path``) and is
enabled and configured now has a link in the toolbar, as its exports have
buttons. See docs/architecture/ui-helpers.md, *Dataset toolbar*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.settings import Settings
from metaseed.ui.app import create_app


def _toolbar(tmp_path, *, enabled: bool = True) -> str:
    state = AppState()
    app = create_app(state)
    app.state.settings = Settings(tmp_path / "settings.json")
    app.state.settings.set_adapter_config("seek", {"url": "http://seek.test"})
    app.state.settings.set_adapter_enabled("seek", enabled)
    client = TestClient(app, follow_redirects=True)
    client.post("/load-example/miappe/1.2")
    page = client.get(f"/dataset/{state.dataset_name}/edit").text
    return page[page.index('data-testid="dataset-bar"') :]


def test_a_configured_plugin_s_page_is_linked_from_the_toolbar(tmp_path) -> None:
    bar = _toolbar(tmp_path)

    assert re.search(
        r'<a href="/seek"[^>]*data-testid="link-page-seek"[^>]*>\s*FAIRDOM-SEEK →', bar
    ), "the toolbar has no link to the FAIRDOM-SEEK page"


def test_a_disabled_plugin_s_page_is_not_linked(tmp_path) -> None:
    # docs/specification/system-specification.md: a disabled adapter's pages
    # are hidden in every host.
    bar = _toolbar(tmp_path, enabled=False)

    assert 'href="/seek"' not in bar
