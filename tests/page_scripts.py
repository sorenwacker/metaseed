"""metaseed's web scripts as a page loads them, for tests that run one in Node.

Every page loads ``escape.js`` before its other scripts, and a script that
builds HTML calls its ``escapeHtml`` without defining it (#722; see
docs/architecture/ui-helpers.md, "Data in the page"). A test that runs a
script outside a page loads it the same way.
"""

from __future__ import annotations

from pathlib import Path

SCRIPTS = (
    Path(__file__).resolve().parents[1] / "src" / "metaseed" / "ui" / "static" / "js"
)


def as_a_page_loads(name: str) -> str:
    """The source of ``static/js/<name>`` preceded by ``escape.js``.

    Args:
        name: The script's file name, such as ``lookup.js``.

    Returns:
        Both sources, joined, ready for ``node -e`` or ``vm.runInThisContext``.
    """
    return (
        (SCRIPTS / "escape.js").read_text(encoding="utf-8")
        + "\n"
        + (SCRIPTS / name).read_text(encoding="utf-8")
    )
