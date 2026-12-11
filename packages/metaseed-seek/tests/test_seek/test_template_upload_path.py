"""The page and the guide name the place SEEK 1.18 takes the ISA Templates (#530).

They said *Templates -> Populate Templates*, an entry SEEK 1.18.3 does not have.
The upload is reached from *Enable/disable features* in the server admin,
through the *Add default Templates* button, shown while ISA-JSON compliance is
enabled (``app/views/admin/features_enabled.html.erb`` in SEEK).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[4]
_PLACES = {
    "page": _ROOT
    / "packages/metaseed-seek/src/metaseed/seek/ui/templates/seek/index.html",
    "guide": _ROOT / "docs/guides/seek-export.md",
}
# The modules whose docstrings tell a reader where an admin installs Templates.
_DESCRIBED_IN = {
    **_PLACES,
    "routes": _ROOT / "packages/metaseed-seek/src/metaseed/seek/ui/routes.py",
    "templates": _ROOT / "packages/metaseed-seek/src/metaseed/seek/templates.py",
}
# Any spelling of the menu entry SEEK 1.18 lacks: "Populate Templates",
# "Templates -> populate", "Templates → Populate".
_POPULATE = re.compile(
    r"populate templates|templates\s*(->|→|>)\s*populate", re.IGNORECASE
)


@pytest.mark.parametrize("place", sorted(_PLACES))
def test_the_template_upload_is_named_as_seek_shows_it(place: str) -> None:
    text = " ".join(_PLACES[place].read_text().split())

    assert "Enable/disable features" in text
    assert "Add default Templates" in text
    assert "Templates → Populate Templates" not in text


@pytest.mark.parametrize("place", sorted(_DESCRIBED_IN))
def test_no_place_names_a_templates_populate_entry(place: str) -> None:
    text = " ".join(_DESCRIBED_IN[place].read_text().split())

    assert not _POPULATE.search(text), _POPULATE.search(text)


def test_the_guide_names_seek_s_upload_page() -> None:
    text = _PLACES["guide"].read_text()

    assert "/templates/default_templates" in text
