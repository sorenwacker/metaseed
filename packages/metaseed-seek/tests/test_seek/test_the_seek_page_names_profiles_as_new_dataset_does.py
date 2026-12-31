"""The SEEK page lists profiles by display name, as **+ New Dataset** does (261231).

Found walking the SEEK tutorial: the page's profile chooser showed code names
such as ``seek-ready-template`` and ``health-ri-core``, so a profile the
reader had named *Pot trial* in the Builder appeared as ``pot-trial``.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.settings import Settings
from metaseed.ui.app import create_app


def _chooser(page: str) -> dict[str, str]:
    select = re.search(
        r'<select name="profile" id="seek-profile".*?</select>', page, re.DOTALL
    )
    assert select
    return dict(
        re.findall(r'<option value="([^"]+)"[^>]*>([^<]*)</option>', select.group(0))
    )


def test_a_profile_is_offered_by_its_display_name(tmp_path) -> None:
    app = create_app(AppState(profile="isa", version="1.0"))
    app.state.settings = Settings(tmp_path / "settings.json")

    offered = _chooser(TestClient(app).get("/seek").text)

    assert offered["seek-ready-template"] == "SEEK-ready template (ISA)"
    assert offered["health-ri-core"] == "Health-RI Core Metadata Schema"
