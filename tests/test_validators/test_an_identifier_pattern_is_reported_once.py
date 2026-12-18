"""One bad identifier is one error (#835, review R099).

A string identifier's declared pattern was checked by the Pydantic model and
again by an engine ``PatternRule``, so ``bad id!`` came back twice.
"""

from __future__ import annotations

import pytest

from metaseed.validators import validate_entity


@pytest.mark.parametrize(
    ("profile", "version", "entity", "field", "data"),
    [
        ("seek", "1.0", "Study", "identifier", {"title": "x"}),
        ("miappe", "1.2", "Investigation", "unique_id", {"title": "x"}),
    ],
)
def test_a_bad_identifier_is_one_error(
    profile: str, version: str, entity: str, field: str, data: dict
) -> None:
    errors = validate_entity(
        {**data, field: "bad id!"}, entity, profile=profile, version=version
    )

    assert len([e for e in errors if e.field == field]) == 1
