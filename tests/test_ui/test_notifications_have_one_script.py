"""One script draws the notifications, and every page that shows them loads it.

The Explorer defined its own ``showNotification`` and the Spec Builder's Save
its own timer; both removed an error after five seconds, where the dataset
pages keep it until it is closed. See docs/architecture/ui-helpers.md.
"""

from __future__ import annotations

import re
from pathlib import Path

from metaseed.ui.app import TEMPLATES_DIR

STATIC_JS = TEMPLATES_DIR.parent / "static" / "js"
SCRIPT = "notifications.js"
_DEFINITION = re.compile(
    r"function\s+(showNotification|armNotifications?)\b"
    r"|\b(showNotification|armNotifications?)\s*=\s*(function|\()"
)


def _sources() -> list[Path]:
    return sorted(STATIC_JS.glob("*.js")) + sorted(TEMPLATES_DIR.rglob("*.html"))


def test_only_the_notification_script_defines_them() -> None:
    defined_in = {
        path.name for path in _sources() if _DEFINITION.search(path.read_text())
    }

    assert defined_in == {SCRIPT}


def test_every_page_with_notifications_loads_the_script() -> None:
    pages = [
        path
        for path in TEMPLATES_DIR.rglob("*.html")
        if 'id="notification-container"' in (text := path.read_text())
        and "<!DOCTYPE html>" in text
    ]

    assert len(pages) >= 3, "the pages with notifications were not found"
    missing = [p.name for p in pages if f"/js/{SCRIPT}" not in p.read_text()]
    assert missing == []
