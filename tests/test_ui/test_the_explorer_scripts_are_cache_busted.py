"""The explorer's scripts are named by content hash, so an edit reaches the browser.

`explore-graph.js` sat at `?v=1` while its contents changed, so a browser that
had loaded the page once drew the old canvas and the change looked like it had
not been made. A hand-kept number moved only when someone remembered; since
261229 ``make stylesheet`` writes the file's hash into the link
(docs/architecture/ui-helpers.md).
"""

from __future__ import annotations

import re
from pathlib import Path

TEMPLATE = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "metaseed"
    / "ui"
    / "templates"
    / "explore"
    / "index.html"
)

SCRIPTS = ("explore-graph.js", "explore-panel.js")


def test_every_explorer_script_is_loaded_with_a_version() -> None:
    page = TEMPLATE.read_text()

    for script in SCRIPTS:
        assert re.search(rf"js/{re.escape(script)}\?h=[0-9a-f]{{12}}\"", page), (
            f"{script} is not loaded by its content hash, so a browser that has "
            "the page cached keeps running the previous version of it"
        )


def test_no_explorer_script_is_loaded_unversioned() -> None:
    """A second, unversioned tag would defeat the versioned one."""
    page = TEMPLATE.read_text()

    for script in SCRIPTS:
        for match in re.finditer(rf"{re.escape(script)}([\"'?])", page):
            assert match.group(1) == "?", (
                f"{script} is referenced without a version somewhere on the page"
            )
