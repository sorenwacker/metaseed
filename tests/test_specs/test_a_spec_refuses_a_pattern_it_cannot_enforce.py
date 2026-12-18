"""A spec refuses a pattern its validation engine cannot compile (#713).

A pattern is enforced by Pydantic, whose engine is Rust ``regex``: linear
time, and without lookahead, lookbehind or backreferences. A spec holding such
a pattern loaded, and every validation of the entity then failed while
building its model.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from metaseed import MetaseedClient
from metaseed.api.errors import InvalidSpecError
from metaseed.session.state import AppState
from metaseed.specs.schema import Constraints, ValidationRuleSpec
from metaseed.ui.app import create_app

LOOKBEHIND = r"^(?<=a)b$"
BACKREFERENCE = r"^(a)\1$"


@pytest.mark.parametrize("pattern", [LOOKBEHIND, BACKREFERENCE])
def test_a_field_pattern_the_engine_cannot_compile_is_refused(pattern) -> None:
    with pytest.raises(ValueError, match="cannot be enforced") as refused:
        Constraints(pattern=pattern)

    assert pattern in str(refused.value)


def test_a_rule_pattern_the_engine_cannot_compile_is_refused() -> None:
    with pytest.raises(ValueError, match="cannot be enforced"):
        ValidationRuleSpec(name="code_shape", field="code", pattern=LOOKBEHIND)


def test_a_pattern_the_engine_compiles_is_kept() -> None:
    assert Constraints(pattern=r"^PXD[0-9]+$").pattern == r"^PXD[0-9]+$"
    assert Constraints(pattern="None").pattern is None


def test_a_spec_with_such_a_pattern_does_not_load() -> None:
    spec = {
        "name": "test-uncompilable-pattern",
        "version": "1.0",
        "root_entity": "A",
        "entities": {
            "A": {
                "fields": [
                    {"name": "id", "type": "string", "required": True},
                    {
                        "name": "code",
                        "type": "string",
                        "constraints": {"pattern": LOOKBEHIND},
                    },
                ]
            }
        },
    }

    with pytest.raises(InvalidSpecError, match="cannot be enforced"):
        MetaseedClient.from_spec(spec)


def test_the_field_editor_says_why_the_pattern_was_not_saved() -> None:
    client = TestClient(create_app(AppState()))
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Thing"})
    client.post(
        "/spec-builder/entity/Thing/field",
        data={"name": "code", "field_type": "string"},
    )

    page = client.put(
        "/spec-builder/entity/Thing/field/0",
        data={"name": "code", "field_type": "string", "pattern": LOOKBEHIND},
    ).text

    assert "Field not saved" in page
    assert "cannot be enforced" in page
    editor = client.get("/spec-builder/entity/Thing/field/0").text
    assert "(?&lt;=a)" not in editor and "(?<=a)" not in editor
