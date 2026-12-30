"""The SEEK page names itself in its title (261230).

Every page drawn from metaseed's ``base.html`` was titled *Metaseed*, so the
SEEK page's tab could not be told from the dataset's. See the core's
docs/architecture/ui-helpers.md, *Page titles*.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.settings import Settings
from metaseed.ui.app import create_app


def test_the_seek_page_is_titled_by_its_service(tmp_path) -> None:
    app = create_app(AppState(profile="isa", version="1.0"))
    app.state.settings = Settings(tmp_path / "settings.json")

    page = TestClient(app).get("/seek").text

    title = re.search(r"<title>(.*?)</title>", page, re.DOTALL)
    assert title and " ".join(title.group(1).split()) == "FAIRDOM-SEEK - Metaseed"
