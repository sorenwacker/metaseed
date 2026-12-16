"""An entity whose fields conflict is a ``conflict``, and the graph draws it (#785).

The guide's legend, the visualizer's colours, the reports' badge and icon and
the statistics all handle a conflicting entity, but the comparator only ever
called one ``modified``. The graph script decided the border itself from that
state, against the page's rule that the server sends complete styling.
"""

from __future__ import annotations

import re
from typing import Self

from metaseed.specs.merge import DiffType, compare
from metaseed.specs.merge.visualizer import DiffVisualizer
from metaseed.specs.schema import ProfileSpec
from metaseed.ui.app import STATIC_DIR

GRAPH_SCRIPT = STATIC_DIR / "js" / "explore-graph.js"


def _spec(name: str, size_type: str, note: str) -> ProfileSpec:
    return ProfileSpec.model_validate(
        {
            "name": name,
            "version": "1.0",
            "root_entity": "Plot",
            "entities": {
                "Plot": {
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True},
                        {"name": "size", "type": size_type},
                    ]
                },
                "Note": {
                    "description": note,
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True}
                    ],
                },
            },
        }
    )


class _Loader:
    def __init__(self: Self, specs: dict[str, ProfileSpec]) -> None:
        self._specs = specs

    def load_profile(self: Self, version: str, profile: str) -> ProfileSpec:
        return self._specs[profile]


def _comparison():
    loader = _Loader(
        {"a": _spec("a", "string", "old"), "b": _spec("b", "integer", "new")}
    )
    return compare([("a", "1.0"), ("b", "1.0")], loader=loader)


def test_an_entity_with_a_conflicting_field_is_a_conflict() -> None:
    kinds = {e.entity_name: e.diff_type for e in _comparison().entity_diffs}

    assert kinds == {"Plot": DiffType.CONFLICT, "Note": DiffType.MODIFIED}


def test_both_count_as_modified_entities() -> None:
    assert _comparison().statistics.modified_entities == 2


def test_the_server_sends_the_border_and_no_tooltip_markup() -> None:
    nodes = {
        n["label"]: n for n in DiffVisualizer().build_diff_graph(_comparison())["nodes"]
    }

    assert nodes["Plot"]["borderWidth"] == 3
    assert nodes["Note"]["borderWidth"] == 2
    assert all("title" not in node for node in nodes.values())


def test_the_graph_script_draws_the_border_it_is_sent() -> None:
    config = re.search(
        r"function buildNodeConfig\(.*?\n\}", GRAPH_SCRIPT.read_text(), re.DOTALL
    )

    assert config
    assert "borderWidth: node.borderWidth" in config.group(0)
    assert (
        "diffType" not in config.group(0).split("borderWidth", 1)[1].split("\n", 1)[0]
    )
