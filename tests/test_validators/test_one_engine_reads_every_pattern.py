"""One engine reads every spec pattern, the same way on every field (#715).

A field's pattern was matched by the Pydantic model's Rust engine, which
searches the value, on ``string`` fields, and by the ``regex`` module's
``match``, which anchors at the start, on ``uri`` fields, the identifier and
``pattern`` rules. An unanchored pattern therefore accepted a value on one field
and refused the same value on the next.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import metaseed
from metaseed import MetaseedClient
from metaseed.validators.rules import PatternRule, UniqueIdPatternRule


def _issues(**values: str) -> list[str]:
    spec = {
        "name": "test-anchoring",
        "version": "1.0",
        "root_entity": "A",
        "entities": {
            "A": {
                "fields": [
                    {"name": "id", "type": "string", "required": True},
                    {
                        "name": "code",
                        "type": "string",
                        "constraints": {"pattern": "example"},
                    },
                    {
                        "name": "link",
                        "type": "uri",
                        "constraints": {"pattern": "example"},
                    },
                ]
            }
        },
    }
    client = MetaseedClient.from_spec(spec)
    client.create_entity("A", {"id": "a1", **values}, skip_validation=True)
    return [issue.field for issue in client.validate().issues]


def test_an_unanchored_pattern_is_read_alike_on_a_string_and_a_uri_field() -> None:
    assert _issues(code="x-example", link="https://x.org/example") == []
    assert sorted(_issues(code="x-other", link="https://x.org/other")) == [
        "code",
        "link",
    ]


def test_a_pattern_rule_searches_the_value() -> None:
    rule = PatternRule(field="code", pattern="example")

    assert rule.validate({"code": "x-example"}) == []
    assert rule.validate({"code": "x-other"})


def test_an_identifier_pattern_searches_the_value() -> None:
    rule = UniqueIdPatternRule(field="id", pattern="[0-9]{3}")

    assert rule.validate({"id": "ABC-123"}) == []


@pytest.mark.parametrize("value", ["abc", "abc\n"])
def test_an_anchored_pattern_holds_the_whole_value(value) -> None:
    """``$`` is the end of the value; Python's ``$`` also passed a trailing newline."""
    rule = PatternRule(field="code", pattern="^abc$")

    assert (rule.validate({"code": value}) == []) is (value == "abc")


def test_a_catastrophic_pattern_is_answered_fast() -> None:
    import time

    rule = PatternRule(field="code", pattern=r"^(a+)+$")

    start = time.monotonic()
    found = rule.validate({"code": "a" * 5000 + "!"})

    assert time.monotonic() - start < 1.0
    assert found


def test_no_module_compiles_a_pattern_with_another_engine() -> None:
    """Only ``specs/patterns.py`` turns a spec pattern into a matcher."""
    root = Path(metaseed.__file__).parent
    others = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = [a.name for a in node.names]
                module = getattr(node, "module", None)
                if "regex" in names or module == "regex":
                    others.append(f"{path.relative_to(root)}:{node.lineno}")
    assert others == [], others
