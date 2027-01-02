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


#: A link to a static script or stylesheet in a template, with its hash query.
#: A link to a static script or stylesheet: through ``/static/``, or through
#: ``{{ static_url }}/``, which the Spec Builder's frame uses because a host
#: serves metaseed's static files at an address of its own.
_STATIC_LINK = re.compile(
    r"(?P<prefix>/static/|\{\{\s*static_url\s*\}\}/)"
    r'(?P<path>[\w./-]+\.(?:css|js))(?:\?[^"]*)?(?=")'
)


def static_links(template: Path) -> list[tuple[str, str]]:
    """The static scripts and stylesheets a template links, with the link's query.

    Args:
        template: A Jinja2 template.

    Returns:
        ``(path under STATIC_DIR, link as written)`` for each link.
    """
    text = template.read_text(encoding="utf-8")
    return [(m["path"], m[0]) for m in _STATIC_LINK.finditer(text)]


def stamp_static_links(templates: Path = TEMPLATES_DIR) -> list[Path]:
    """Write each linked file's content hash into its links in the templates.

    A changed file gets a new address, so a browser that cached the old one
    fetches it (docs/architecture/ui-helpers.md). Written into the template
    rather than computed while rendering, so a page renders the same in any
    Jinja2 environment: a host's, or a plugin test's of its own.

    Args:
        templates: The template directory; metaseed's by default.

    Returns:
        The templates that changed.
    """
    changed = []
    for template in sorted(templates.rglob("*.html")):
        text = template.read_text(encoding="utf-8")
        updated = _STATIC_LINK.sub(
            lambda m: f"{m['prefix']}{m['path']}?h={part_hash(STATIC_DIR / m['path'])}",
            text,
        )
        if updated != text:
            template.write_text(updated, encoding="utf-8")
            changed.append(template)
    return changed


def stylesheet_parts(entry: Path = STYLESHEET) -> list[Path]:
    """The parts an entry stylesheet imports, in import order.

    Args:
        entry: A stylesheet of ``@import url("part.css?h=<hash>");`` rules,
            its parts beside it; metaseed's ``style.css`` by default.

    Returns:
        The paths of the parts.
    """
    text = entry.read_text(encoding="utf-8")
    return [entry.parent / match["part"] for match in _IMPORT.finditer(text)]


def stamp_stylesheet(entry: Path = STYLESHEET) -> bool:
    """Write each part's current hash into its import in the entry stylesheet.

    Args:
        entry: The entry stylesheet; metaseed's ``style.css`` by default. A
            host that splits its own stylesheet the same way passes its own.

    Returns:
        Whether the entry stylesheet changed.
    """
    text = entry.read_text(encoding="utf-8")

    def stamped(match: re.Match[str]) -> str:
        part = entry.parent / match["part"]
        return f'@import url("{match["part"]}?h={part_hash(part)}");'

    updated = _IMPORT.sub(stamped, text)
    if updated == text:
        return False
    entry.write_text(updated, encoding="utf-8")
    return True


def stylesheet_text(entry: Path = STYLESHEET) -> str:
    """A stylesheet's rules as a browser applies them.

    The entry stylesheet holds only imports, so a rule is in one of its
    parts; a test or a host that reads a rule reads this, not one file.

    Args:
        entry: The entry stylesheet; metaseed's ``style.css`` by default.

    Returns:
        The parts' text, joined in import order.
    """
    return "".join(part.read_text(encoding="utf-8") for part in stylesheet_parts(entry))
