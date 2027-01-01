"""The HTML comparison report colours each state as the Explorer's canvas does.

The report kept colours of its own: an added entity's row was green, the colour
the canvas and the legend give an unchanged one, and an unchanged row grey. A
reader moving from the canvas to the report read the colours backwards.
"""

from __future__ import annotations

import re

from metaseed.specs.merge.change_report import comparison_report
from metaseed.specs.merge.models import DiffType
from metaseed.specs.merge.visualizer import DiffVisualizer


def _state_backgrounds(html: str) -> dict[str, str]:
    return dict(
        re.findall(
            r"^\s*\.([a-z]+)\s*\{\s*background:\s*(#[0-9a-f]{6})", html, re.MULTILINE
        )
    )


def test_each_state_has_the_canvas_background_in_the_html_report() -> None:
    html = comparison_report(
        [("isa", "1.0"), ("seek", "1.0"), ("miappe", "1.2")], "html"
    )
    backgrounds = _state_backgrounds(html)

    for diff_type in DiffType:
        assert (
            backgrounds.get(diff_type.value)
            == DiffVisualizer.COLORS[diff_type]["background"]
        ), diff_type.value
