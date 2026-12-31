"""Opening your own specification says Editing, not Cloned from (261231).

Walking the SEEK tutorial, **Edit v1.0** on the start page opened the user's
own *pot-trial* with the note *Cloned from pot-trial v1.0*, as if Save would
make a copy. See docs/guides/spec-builder.md, *Saving*.
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from tests.test_upgrade import PROFILE, install


def _note(page: str) -> str:
    found = re.search(r'class="template-badge">(.*?)</span>', page, re.DOTALL)
    assert found, "no note beside the entity count"
    return " ".join(found.group(1).split())


def test_your_own_specification_opens_as_editing(tmp_path: Path, monkeypatch) -> None:
    install(tmp_path, monkeypatch, ("1.0",))
    client = TestClient(create_app(AppState()))

    page = client.post(f"/spec-builder/clone/{PROFILE}/1.0").text

    assert _note(page) == f"Editing {PROFILE} v1.0"


def test_a_renamed_copy_of_it_is_cloned(tmp_path: Path, monkeypatch) -> None:
    install(tmp_path, monkeypatch, ("1.0",))
    client = TestClient(create_app(AppState()))
    client.post(f"/spec-builder/clone/{PROFILE}/1.0")

    # The Profile tab sends all its fields, as the browser does.
    form = {"name": "test-trial-copy", "version": "1.0", "root_entity": "Trial"}
    renamed = client.post("/spec-builder/profile-metadata", data=form)
    assert "Applied" in renamed.text, renamed.text
    page = client.get("/spec-builder").text

    assert _note(page) == f"Cloned from {PROFILE} v1.0"
