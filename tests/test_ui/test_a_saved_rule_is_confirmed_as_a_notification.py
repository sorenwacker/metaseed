"""A saved rule says so in the page's notifications (261231).

The rules list drew *Rule updated* as a line above the rules, which stayed
until the list was next drawn: it was still there after the specification's
**Save**, in the tutorial's screenshot of the finished specification. A
confirmation goes into ``#notification-container``, where
``static/js/notifications.js`` fades it like every other.
"""

from __future__ import annotations

from html.parser import HTMLParser

from fastapi.testclient import TestClient

from metaseed.ui.app import create_app


class _Elements(HTMLParser):
    """Each element's attributes and text, in document order."""

    def __init__(self) -> None:
        super().__init__()
        self.elements: list[dict[str, str]] = []
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.elements.append({k: v or "" for k, v in attrs})

    def handle_data(self, data: str) -> None:
        self.text.append(data.strip())


def _save_a_rule() -> str:
    client = TestClient(create_app())
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Survey"})
    client.post("/spec-builder/validation-rule", data={"name": "has_a_title"})
    answer = client.put(
        "/spec-builder/validation-rule/0",
        data={"name": "has_a_title", "rule_type": "conditional", "condition": "title"},
    )
    assert answer.status_code == 200
    return answer.text


def test_the_saved_rule_is_announced_in_the_notifications() -> None:
    parser = _Elements()
    parser.feed(_save_a_rule())

    assert {"hx-swap-oob": "beforeend:#notification-container"} in parser.elements
    assert {"class": "notification notification-success"} in parser.elements
    assert "Rule saved" in parser.text
    assert not any("form-success" in e.get("class", "") for e in parser.elements)
