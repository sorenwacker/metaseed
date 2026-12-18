"""Deleting an entity removes what names it (#719).

``SpecBuilder.delete_entity`` left every reference to the deleted entity in the
draft, while the hub's spec builder cleared them with a copy of its own: the
same delete left two different drafts.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.specs.builder import SpecBuilder
from metaseed.ui.app import create_app


def _draft() -> SpecBuilder:
    builder = SpecBuilder.empty("test-delete", "1.0")
    builder.add_entity("Study")
    builder.add_entity("Sample")
    builder.add_entity("Assay")
    builder.add_field("Study", "samples", "list", items="Sample")
    builder.add_field("Assay", "sample_ref", "string", reference="Sample.identifier")
    builder.add_rule("only_samples", applies_to="Sample")
    builder.add_rule("samples_and_assays", applies_to=["Sample", "Assay"])
    builder.add_rule(
        "points_at_sample", applies_to="Assay", reference="Sample.identifier"
    )
    builder.set_root_entity("Sample")
    return builder


def test_the_field_nesting_it_goes() -> None:
    builder = _draft()

    builder.delete_entity("Sample")

    assert "samples" not in [f.name for f in builder.spec.entities["Study"].fields]


def test_a_reference_to_it_is_cleared_and_the_field_stays() -> None:
    builder = _draft()

    builder.delete_entity("Sample")

    [sample_ref] = [
        f for f in builder.spec.entities["Assay"].fields if f.name == "sample_ref"
    ]
    assert sample_ref.reference is None


def test_rules_lose_it() -> None:
    builder = _draft()

    builder.delete_entity("Sample")

    rules = {r.name: r for r in builder.spec.validation_rules}
    assert "only_samples" not in rules
    assert rules["samples_and_assays"].applies_to == ["Assay"]
    assert rules["points_at_sample"].reference is None


def test_the_draft_names_nothing_that_is_gone() -> None:
    builder = _draft()

    builder.delete_entity("Sample")

    assert builder.spec.root_entity == ""
    assert "Sample" not in builder.to_yaml()
    assert not [issue for issue in builder.validate() if "Sample" in issue]


def test_the_web_spec_builder_deletes_the_same_way() -> None:
    state = AppState()
    client = TestClient(create_app(state))
    client.post("/spec-builder/new")
    for name in ("Study", "Sample"):
        client.post("/spec-builder/entity", data={"name": name})
    client.post(
        "/spec-builder/entity/Study/field",
        data={"name": "samples", "field_type": "list", "items": "Sample"},
    )

    client.delete("/spec-builder/entity/Sample")

    fields = state.spec_builder.spec.entities["Study"].fields
    assert "samples" not in [f.name for f in fields]
