"""The page and the guide name the place SEEK 1.18 takes the ISA Templates (#530).

They said *Templates -> Populate Templates*, an entry SEEK 1.18.3 does not have.
The upload is reached from *Enable/disable features* in the server admin,
through the *Add default Templates* button, shown while ISA-JSON compliance is
enabled (``app/views/admin/features_enabled.html.erb`` in SEEK).
"""

from __future__ import annotations

from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[4]
_PLACES = {
    "page": _ROOT
    / "packages/metaseed-seek/src/metaseed/seek/ui/templates/seek/index.html",
    "guide": _ROOT / "docs/guides/seek-export.md",
}


@pytest.mark.parametrize("place", sorted(_PLACES))
def test_the_template_upload_is_named_as_seek_shows_it(place: str) -> None:
    text = " ".join(_PLACES[place].read_text().split())

    assert "Enable/disable features" in text
    assert "Add default Templates" in text
    assert "Templates → Populate Templates" not in text
