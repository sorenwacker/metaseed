"""The dataset-level passes see every child of a parent (#834, review R086).

They read a second copy of the child embedding without its list branch: when a
parent's list field was stored as ``null``, each child replaced the one before,
and a broken reference in an earlier child went unreported.
"""

from __future__ import annotations

import pytest

from metaseed import MetaseedClient
from metaseed.services.terms import TermRouter


@pytest.mark.parametrize("stored", [{"observation_units": None}, {}])
def test_a_broken_reference_in_an_earlier_child_is_reported(stored: dict) -> None:
    client = MetaseedClient("miappe", "1.2")
    client.load(
        {
            "entities": [
                {
                    "_type": "Investigation",
                    "_node_id": "inv",
                    "unique_id": "INV-1",
                    "title": "Drought",
                },
                {
                    "_type": "Study",
                    "_node_id": "s1",
                    "_parent_id": "inv",
                    "unique_id": "STU-1",
                    "title": "A",
                    "investigation_id": "INV-1",
                    **stored,
                },
                {
                    "_type": "ObservationUnit",
                    "_node_id": "ou1",
                    "_parent_id": "s1",
                    "unique_id": "OU-1",
                    "study_id": "STU-1",
                    "biological_material_id": "BM-NOPE",
                },
                {
                    "_type": "ObservationUnit",
                    "_node_id": "ou2",
                    "_parent_id": "s1",
                    "unique_id": "OU-2",
                    "study_id": "STU-1",
                },
            ]
        }
    )

    result = client.validate(TermRouter(sources=[]), enabled=lambda _key: False)

    assert any("BM-NOPE" in issue.message for issue in result.issues)


def test_validation_embeds_children_through_the_one_function() -> None:
    import ast
    from pathlib import Path

    from metaseed.api import validation

    tree = ast.parse(Path(validation.__file__).read_text(encoding="utf-8"))
    assert "field_holding" not in {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
