"""Every spec edit goes through SpecBuilder, which refuses what breaks the draft (#717).

The web spec builder edited the spec in place. Pydantic does not validate an
assignment, so its field, rule, entity, metadata and root edits skipped the
checks the library runs: they reported success on a draft that was refused
only when it was saved or loaded.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import metaseed.ui.spec_builder as spec_builder_ui
from metaseed.session.state import AppState
from metaseed.specs.builder import SpecBuilder
from metaseed.specs.schema import FieldType
from metaseed.ui.app import create_app


@pytest.fixture
def ui() -> tuple[TestClient, AppState]:
    state = AppState()
    client = TestClient(create_app(state))
    client.post("/spec-builder/new")
    client.post("/spec-builder/entity", data={"name": "Thing"})
    for name in ("code", "title"):
        client.post(
            "/spec-builder/entity/Thing/field",
            data={"name": name, "field_type": "string"},
        )
    return client, state


def _fields(state: AppState) -> list:
    return state.spec_builder.spec.entities["Thing"].fields


def _put_field(client: TestClient, idx: int, **form: object) -> str:
    return client.put(
        f"/spec-builder/entity/Thing/field/{idx}",
        data={"field_type": "string", **form},
    ).text


def test_a_field_renamed_onto_a_sibling_is_not_saved(ui) -> None:
    client, state = ui
    idx = [f.name for f in _fields(state)].index("title")

    page = _put_field(client, idx, name="code")

    assert "already exists" in page
    assert [f.name for f in _fields(state)].count("code") == 1


def test_a_second_identifier_is_not_saved(ui) -> None:
    client, state = ui
    names = [f.name for f in _fields(state)]
    _put_field(client, names.index("code"), name="code", is_identifier="true")

    page = _put_field(client, names.index("title"), name="title", is_identifier="true")

    assert "Field not saved" in page
    assert sum(bool(f.is_identifier) for f in _fields(state)) == 1


def test_a_rule_renamed_onto_another_rule_is_not_saved(ui) -> None:
    client, state = ui
    for name in ("first", "second"):
        client.post("/spec-builder/validation-rule", data={"name": name})

    page = client.put(
        "/spec-builder/validation-rule/1", data={"name": "first", "applies_to": "all"}
    ).text

    assert "already exists" in page
    assert [r.name for r in state.spec_builder.spec.validation_rules] == [
        "first",
        "second",
    ]


def test_a_rule_cannot_lose_its_name(ui) -> None:
    client, state = ui
    client.post("/spec-builder/validation-rule", data={"name": "first"})

    client.put(
        "/spec-builder/validation-rule/0", data={"name": " ", "applies_to": "all"}
    )

    assert [r.name for r in state.spec_builder.spec.validation_rules] == ["first"]


def test_an_unknown_root_entity_is_reported_not_saved(ui) -> None:
    client, state = ui

    page = client.post(
        "/spec-builder/profile-metadata",
        data={"name": "test-root", "version": "1.0", "root_entity": "Thingg"},
    ).text

    assert "Thingg" in page and "not found" in page
    assert state.spec_builder.spec.root_entity == "Thing"


def test_saving_with_an_unknown_root_entity_is_refused(ui) -> None:
    client, state = ui

    page = client.post(
        "/spec-builder/save", data={"name": "test-root", "root_entity": "Thingg"}
    ).text

    assert "not found" in page
    assert state.spec_builder.spec.root_entity == "Thing"


def _builder() -> SpecBuilder:
    builder = SpecBuilder.empty("test-builder", "1.0")
    builder.add_entity("Study")
    builder.add_entity("Sample")
    builder.add_field("Study", "code", FieldType.STRING)
    builder.add_field("Study", "title", FieldType.STRING)
    builder.add_field("Sample", "study_code", FieldType.STRING, reference="Study.code")
    builder.add_rule("first", applies_to="all")
    builder.add_rule("second", applies_to="all")
    return builder


@pytest.mark.parametrize("new_name", ["title", "Bad Name"])
def test_the_library_refuses_a_field_rename_it_cannot_hold(new_name) -> None:
    builder = _builder()

    with pytest.raises(ValueError, match=r"already exists|Field name"):
        builder.update_field("Study", "code", name=new_name)

    assert [f.name for f in builder.spec.entities["Study"].fields] == ["code", "title"]


def test_a_field_rename_rewrites_the_references_to_it() -> None:
    builder = _builder()

    builder.update_field("Study", "code", name="study_id")

    [reference] = [f.reference for f in builder.spec.entities["Sample"].fields]
    assert reference == "Study.study_id"


@pytest.mark.parametrize("new_name", ["first", "", "  "])
def test_the_library_refuses_a_rule_rename_it_cannot_hold(new_name) -> None:
    builder = _builder()

    with pytest.raises(ValueError, match=r"already exists|needs a name"):
        builder.update_rule("second", name=new_name)

    assert [r.name for r in builder.spec.validation_rules] == ["first", "second"]


def test_a_constraint_edit_runs_the_field_checks() -> None:
    builder = _builder()
    builder.add_field("Study", "counts", FieldType.LIST, items="integer")

    with pytest.raises(ValueError, match="pattern"):
        builder.update_field_constraints("Study", "counts", pattern="^1$")

    [counts] = [f for f in builder.spec.entities["Study"].fields if f.name == "counts"]
    assert counts.constraints is None


def test_the_entity_editor_s_seek_role_goes_through_the_library() -> None:
    builder = _builder()

    builder.update_entity("Study", seek_role="Study")
    assert builder.spec.entities["Study"].seek.role == "Study"

    builder.update_entity("Study", seek_role=None)
    assert builder.spec.entities["Study"].seek is None


_MUTATORS = {"append", "extend", "insert", "pop", "remove", "clear", "update"}


def _edits_outside_the_state(source: str) -> list[str]:
    """Assignments, deletions and mutating calls not on ``builder.<attr>``."""

    def on_the_state(node: ast.expr) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "builder"
        )

    found = []
    for node in ast.walk(ast.parse(source)):
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AugAssign | ast.AnnAssign):
            targets = [node.target]
        elif isinstance(node, ast.Delete):
            targets = node.targets
        # An attribute is an object's; a subscript only when its collection is
        # (``entity.fields[i]``), not a dict the route builds for itself.
        found.extend(
            f"line {node.lineno}: {ast.unparse(target)}"
            for target in targets
            if (isinstance(target, ast.Attribute) and not on_the_state(target))
            or (
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Attribute | ast.Subscript)
            )
        )
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in _MUTATORS
            and isinstance(node.func.value, ast.Attribute | ast.Subscript)
        ):
            found.append(f"line {node.lineno}: {ast.unparse(node.func)}()")
    return found


def test_no_spec_builder_route_edits_the_spec_itself() -> None:
    """A route changes only its own ``builder`` state; the spec goes through SpecBuilder."""
    package = Path(spec_builder_ui.__file__).parent
    edits = {
        path.name: found
        for path in sorted(package.glob("routes_*.py"))
        if (found := _edits_outside_the_state(path.read_text(encoding="utf-8")))
    }

    assert edits == {}, edits
