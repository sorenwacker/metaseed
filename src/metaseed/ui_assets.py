"""Where the web interface's packaged templates and static files are (#849).

The web interface mounts these, and a host that serves metaseed's pages and
scripts beside its own (metaseed-hub) reads them here: they are declared
integration surface (``metaseed.integration_surface.DECLARED``). This module
imports neither a web framework nor the web package: a host that only
mounts the files does not load the interface.
"""

from __future__ import annotations

from pathlib import Path

_UI_DIR = Path(__file__).parent / "ui"

#: Jinja2 templates of the web interface: pages, partials and macros.
TEMPLATES_DIR = _UI_DIR / "templates"

#: Scripts, styles and images, served at ``/static``.
STATIC_DIR = _UI_DIR / "static"
