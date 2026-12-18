"""A field with allowed values is a dropdown in the entity form (#535).

The form rendered every string field as a text box, so a field whose
specification lists its values (``constraints.enum``) could be filled with
anything, while the hub's form and the workbook offered a list. A field's
``options`` are suggestions (#776): a text box that lists them and accepts any
value.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jinja2 import Environment, FileSystemLoader

from metaseed.session.state import AppState
from metaseed.specs.schema import FieldSpec
from metaseed.ui.app import TEMPLATES_DIR, create_app

_PROFILE = """\
version: '1.0'
name: test-allowed-values
root_entity: Thing
entities:
  Thing:
    fields:
    - name: identifier
      type: string
      required: true
      example: T1
    - name: layout
      type: string
      required: true
      example: PAIRED
      constraints:
        enum: [SINGLE, PAIRED]
    - name: access
      type: string
      example: 'Yes'
      options: ['Yes', 'No', 'It depends']
"""


def test_the_enum_is_the_allowed_values() -> None:
    both = FieldSpec(
        name="f", type="string", options=["a"], constraints={"enum": ["b"]}
    )
    options_only = FieldSpec(name="f", type="string", options=["a"])
    neither = FieldSpec(name="f", type="string")

    assert both.allowed_values() == ["b"]
    assert options_only.allowed_values() is None
    assert neither.allowed_values() is None


@pytest.fixture
def form_html(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    spec_dir = tmp_path / "metaseed" / "specs" / "test-allowed-values" / "1.0"
    spec_dir.mkdir(parents=True)
    (spec_dir / "profile.yaml").write_text(_PROFILE)
    state = AppState(profile="test-allowed-values", version="1.0")
    response = TestClient(create_app(state)).get(
        "/form/Thing?profile=test-allowed-values&version=1.0"
    )
    assert response.status_code == 200, response.text
    return response.text


def _select(html: str, field: str) -> str:
    found = re.search(rf'<select[^>]*name="{field}"[^>]*>.*?</select>', html, re.DOTALL)
    assert found is not None, f"no dropdown for {field}"
    return found.group(0)


def _choices(select: str) -> list[str]:
    return re.findall(r'<option value="([^"]*)"', select)


def test_a_required_enum_field_is_a_dropdown_that_must_be_chosen(
    form_html: str,
) -> None:
    select = _select(form_html, "layout")

    assert _choices(select) == ["", "SINGLE", "PAIRED"]
    assert re.search(r"<select[^>]*\brequired\b", select)
    assert "selected" not in select


def test_a_field_with_suggestions_is_a_text_box_that_lists_them(
    form_html: str,
) -> None:
    box = re.search(r'<input[^>]*name="access"[^>]*>', form_html)
    assert box is not None, "no text box for access"
    listed = re.search(r'list="([^"]+)"', box.group(0))
    assert listed is not None, "the text box lists no suggestions"
    datalist = re.search(
        rf'<datalist id="{listed.group(1)}">(.*?)</datalist>', form_html, re.DOTALL
    )
    assert datalist is not None
    assert _choices(datalist.group(1)) == ["Yes", "No", "It depends"]


def _render(value: str) -> str:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=True)
    field = {
        "name": "layout",
        "type": "string",
        "required": False,
        "allowed_values": ["SINGLE", "PAIRED"],
    }
    return env.get_template("partials/field.html").render(
        field=field, values={"layout": value}, auto_fields=[]
    )


def test_the_stored_value_is_selected() -> None:
    select = _select(_render("PAIRED"), "layout")

    assert re.search(r'<option value="PAIRED"[^>]*selected', select)


def test_a_stored_value_outside_the_list_stays_selected_and_is_marked() -> None:
    select = _select(_render("paired-end"), "layout")

    option = re.search(r'<option value="paired-end"[^>]*>([^<]*)<', select)
    assert option is not None and "selected" in option.group(0)
    assert "not allowed" in option.group(1)
