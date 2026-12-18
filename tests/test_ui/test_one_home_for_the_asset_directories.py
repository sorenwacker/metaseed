"""The packaged templates and static files have one declared location (#849).

``metaseed.ui.assets`` names them; the web interface mounts what it names, and
a host such as metaseed-hub reads them there instead of deriving them from a
module's file. ``ui/app.py`` and ``metaseed.ui.get_templates_dir`` each built
these paths themselves. See docs/specification/api-contract.md.
"""

from __future__ import annotations

import re
from pathlib import Path

import metaseed.ui

_UI = Path(metaseed.ui.__file__).parent
#: A path built from a module's own location into the asset directories.
_BUILT = re.compile(
    r"""(__file__|UI_DIR|\.parent)\)?\s*/\s*["'](static|templates)["']"""
)


def test_the_assets_module_names_both_directories() -> None:
    from metaseed.ui.assets import STATIC_DIR, TEMPLATES_DIR

    assert (STATIC_DIR / "js" / "escape.js").is_file()
    assert (TEMPLATES_DIR / "base.html").is_file()


def test_the_web_interface_mounts_what_the_assets_module_names() -> None:
    from metaseed.ui import app
    from metaseed.ui.assets import STATIC_DIR, TEMPLATES_DIR

    assert app.STATIC_DIR is STATIC_DIR
    assert app.TEMPLATES_DIR is TEMPLATES_DIR


def test_no_other_module_builds_the_asset_paths() -> None:
    builders = [
        f"{path.relative_to(_UI)}:{n}"
        for path in sorted(_UI.rglob("*.py"))
        if path.name != "assets.py" or path.parent != _UI
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _BUILT.search(line)
    ]
    assert builders == []
    assert not hasattr(metaseed.ui, "get_templates_dir")
