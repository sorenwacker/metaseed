"""Where the web interface's packaged templates and static files are (#849).

The web interface mounts these, and a host that serves metaseed's pages and
scripts beside its own (metaseed-hub) reads them here: they are declared
integration surface (``metaseed.integration_surface.DECLARED``). This module
imports neither a web framework nor the web package: a host that only
mounts the files does not load the interface.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

_UI_DIR = Path(__file__).parent / "ui"

#: Jinja2 templates of the web interface: pages, partials and macros.
TEMPLATES_DIR = _UI_DIR / "templates"

#: Scripts, styles and images, served at ``/static``.
STATIC_DIR = _UI_DIR / "static"

#: The stylesheet every page links: ``@import`` rules for its parts, in
#: cascade order, each naming its part by content hash (#632).
STYLESHEET = STATIC_DIR / "css" / "style.css"

_IMPORT = re.compile(r'@import url\("(?P<part>[^"?]+)\?h=(?P<hash>[0-9a-f]*)"\);')


def part_hash(part: Path) -> str:
    """The hash that names a stylesheet part in its import.

    Args:
        part: A part of the stylesheet, beside ``style.css``.

    Returns:
        The first 12 hex digits of the SHA-256 of the part's bytes.
    """
    return hashlib.sha256(part.read_bytes()).hexdigest()[:12]


def stylesheet_parts() -> list[Path]:
    """The parts ``style.css`` imports, in import order."""
    entry = STYLESHEET.read_text(encoding="utf-8")
    return [STYLESHEET.parent / match["part"] for match in _IMPORT.finditer(entry)]


def stamp_stylesheet() -> bool:
    """Write each part's current hash into its import in ``style.css``.

    Returns:
        Whether ``style.css`` changed.
    """
    entry = STYLESHEET.read_text(encoding="utf-8")

    def stamped(match: re.Match[str]) -> str:
        part = STYLESHEET.parent / match["part"]
        return f'@import url("{match["part"]}?h={part_hash(part)}");'

    updated = _IMPORT.sub(stamped, entry)
    if updated == entry:
        return False
    STYLESHEET.write_text(updated, encoding="utf-8")
    return True


def stylesheet_text() -> str:
    """The stylesheet's rules as a browser applies them.

    ``style.css`` holds only imports, so a rule is in one of its parts; a
    test or a host that reads a rule reads this, not one file.

    Returns:
        The parts' text, joined in import order.
    """
    return "".join(part.read_text(encoding="utf-8") for part in stylesheet_parts())
