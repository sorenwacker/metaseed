"""The rule dialog has one control per rule setting (261231).

List Cardinality, Uniqueness and Reference Integrity each had their own
**Field** box, all named ``field``. A browser sends every box of a form,
hidden ones included, and the server keeps the last: a Uniqueness or List
Cardinality rule built in the Builder was saved with the empty Reference
box's value, without its field, and never fired.
"""

from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from metaseed.ui.app import create_app

# The rows of a condition (`when_*`) and of a count's predicate (`where_*`)
# repeat by design: one set of three controls per row.
_ROW_CONTROLS = {
    "when_field",
    "when_op",
    "when_value",
    "where_field",
    "where_op",
    "where_value",
}


class _ControlNames(HTMLParser):
    """The names of a form's controls, as a browser would send them."""

    def __init__(self) -> None:
        super().__init__()
        self.names: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = dict(attrs).get("name")
        if tag in {"input", "select", "textarea"} and name:
            self.names.append(name)


def test_every_rule_setting_has_one_control() -> None:
    client = TestClient(create_app())
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Survey"})
    client.post("/spec-builder/validation-rule", data={"name": "unique_ids"})

    form = client.get("/spec-builder/validation-rule/0")
    parser = _ControlNames()
    parser.feed(form.text)

    repeated = {
        name: count
        for name, count in Counter(parser.names).items()
        if count > 1 and name not in _ROW_CONTROLS
    }
    assert parser.names, "the rule form has no controls"
    assert repeated == {}, f"settings with more than one control: {repeated}"
