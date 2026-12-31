"""The Builder's header shows the specification's current name and unsaved mark (261231).

Both were drawn with the page only: the name typed under **Apply** did not
appear, and the mark (``*``) stayed after **Save**. The header is now its own
partial that asks ``/spec-builder/status`` again on ``specChanged``, which the
editor's script raises after every write that succeeded
(docs/specification/system-specification.md, *Pages in the web interface*).
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from metaseed.ui_assets import STATIC_DIR


def test_the_status_names_the_spec_and_marks_an_unsaved_change() -> None:
    client = TestClient(create_app(AppState()))
    client.post("/spec-builder/new")
    client.post(
        "/spec-builder/profile-metadata",
        data={"name": "test-header-name", "version": "1.0"},
    )

    status = client.get("/spec-builder/status")

    assert status.status_code == 200
    assert '<span class="spec-name">test-header-name</span>' in status.text
    assert 'class="unsaved-indicator"' in status.text
    assert 'hx-trigger="specChanged from:body"' in status.text


def test_every_write_of_the_editor_s_script_announces_the_change() -> None:
    """A write sent past ``sendWrite`` would leave the header stale."""
    core = (Path(STATIC_DIR) / "js" / "spec-builder-core.js").read_text()

    assert "function sendWrite(" in core
    fetches = [m.start() for m in re.finditer(r"(?<![\w.])fetch\(", core)]
    send_write = core.index("function sendWrite(")

    assert len(fetches) == 1
    assert (
        send_write
        < fetches[0]
        < core.index("}", core.index("announceChange();", send_write))
    )
