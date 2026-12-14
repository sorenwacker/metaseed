"""A refused specification names every problem by entity and field (#540).

The loader reported the first validation error only, located by list index
(``entities.Agent.fields.1``), so an author fixed one problem per attempt and
counted fields to find it. metaseed-hub named them ``Agent.agent_type`` in its
own copy of the formatting; the library now has the one copy.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from metaseed.specs.loader import SpecLoadError, parse_profile_text
from metaseed.specs.problems import validation_problems
from metaseed.specs.schema import ProfileSpec

TWO_REFUSED = {
    "name": "test-two-refused",
    "version": "1.0",
    "root_entity": "Agent",
    "entities": {
        "Agent": {
            "fields": [
                {"name": "name", "type": "string", "example": "Ada"},
                {
                    "name": "agent_type",
                    "type": "list",
                    "constraints": {"pattern": "^[a-z]+$"},
                },
                {
                    "name": "roles",
                    "type": "list",
                    "constraints": {"pattern": "^[A-Z]+$"},
                },
            ]
        }
    },
}


def test_each_problem_is_named_by_its_entity_and_field() -> None:
    with pytest.raises(ValidationError) as caught:
        ProfileSpec.model_validate(TWO_REFUSED)

    problems = validation_problems(caught.value, TWO_REFUSED)

    assert [p.split(":")[0] for p in problems] == ["Agent.agent_type", "Agent.roles"]
    assert all("holds no item type" in p for p in problems)
    assert not any("Value error" in p for p in problems)


def test_the_loader_names_every_problem(tmp_path: Path) -> None:
    path = tmp_path / "profile.yaml"

    with pytest.raises(SpecLoadError) as caught:
        parse_profile_text(yaml.safe_dump(TWO_REFUSED), path, "test-two-refused:1.0")

    message = str(caught.value)
    assert "Agent.agent_type:" in message
    assert "Agent.roles:" in message
    assert "fields.1" not in message
