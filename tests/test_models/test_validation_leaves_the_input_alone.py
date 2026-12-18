"""Validating a record leaves the caller's dict as it was (#833, review R091).

The model's before-validator wrote the models it built from nested dicts back
into the dict it was given, so the caller's ``data["studies"][0]`` became a
``Study`` instance. A caller that then loaded the same dict stopped at depth 1:
``examples.py`` deep-copied its input to work around it.
"""

from __future__ import annotations

import copy

from metaseed import get_model


def test_model_validate_does_not_change_the_input() -> None:
    data = {
        "unique_id": "INV-1",
        "title": "Drought",
        "studies": [{"unique_id": "STU-1", "title": "Field trial"}],
    }
    before = copy.deepcopy(data)

    get_model("Investigation", "1.2", profile="miappe").model_validate(data)

    assert data == before
    assert isinstance(data["studies"][0], dict)


def test_keyword_construction_does_not_change_nested_input() -> None:
    studies = [{"unique_id": "STU-1", "title": "Field trial"}]

    get_model("Investigation", "1.2", profile="miappe")(
        unique_id="INV-1", title="Drought", studies=studies
    )

    assert studies == [{"unique_id": "STU-1", "title": "Field trial"}]
