"""Suggested and allowed values are typed one per line in the Builder (261231).

Walking the SEEK tutorial, **Allowed Values** took one value per line and
**Suggested Values** a comma-separated list: a suggestion such as
*Tanzania, United Republic of* became two, and the same list typed in both
gave different values. See docs/guides/spec-builder.md, *Constraints*.
"""

from __future__ import annotations

import html
import re

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app

COUNTRIES = ["Tanzania, United Republic of", "Kenya"]


def _builder_with_a_field(options: str) -> tuple[TestClient, AppState]:
    state = AppState()
    client = TestClient(create_app(state))
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Site"})
    client.post(
        "/spec-builder/entity/Site/field",
        data={"name": "country", "field_type": "string"},
    )
    # The field's settings are written by its form, as the browser sends it.
    saved = client.put(
        "/spec-builder/entity/Site/field/0",
        data={"name": "country", "field_type": "string", "options": options},
    )
    assert saved.status_code == 200, saved.text
    return client, state


def _country(state: AppState):
    (field,) = state.spec_builder.spec.entities["Site"].fields
    return field


def test_a_suggested_value_may_hold_a_comma() -> None:
    _, state = _builder_with_a_field("\n".join(COUNTRIES))

    assert _country(state).options == COUNTRIES


def test_the_suggested_values_come_back_one_per_line() -> None:
    client, _ = _builder_with_a_field("\n".join(COUNTRIES))

    form = client.get("/spec-builder/entity/Site/field/0").text
    found = re.search(
        r'<textarea name="options"[^>]*>(.*?)</textarea>', form, re.DOTALL
    )

    assert found, "Suggested Values is not a box of lines"
    assert html.unescape(found.group(1)).splitlines() == COUNTRIES
