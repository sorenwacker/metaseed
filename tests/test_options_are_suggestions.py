"""A field's ``options`` are suggestions; ``constraints.enum`` is what it allows (#776).

``FieldSpec.allowed_values()`` read ``options`` before ``constraints.enum``, so
forms, the workbook, the heading note, the LinkML export and the merge treated
suggestions as the allowed values while validation never checked them. A
LinkML enum range, which LinkML's tools treat as a closed list, was read as
``options``. Owner decision 2026-12-16: ``options`` are suggestions, never
enforced.
"""

from __future__ import annotations

from typing import Any

from metaseed import MetaseedClient
from metaseed.specs.compare import ChangeKind, compare_specs
from metaseed.specs.heading_note import heading_note
from metaseed.specs.linkml import from_linkml, to_linkml
from metaseed.specs.schema import FieldSpec, ProfileSpec
from metaseed.workbook.export import build_workbook_from_facade
from tests.builtin_specs import builtin_only_loader


def _spec(field: dict[str, Any]) -> ProfileSpec:
    return ProfileSpec.model_validate(
        {
            "name": "test-options",
            "version": "1.0",
            "root_entity": "Thing",
            "entities": {
                "Thing": {
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True},
                        {"name": "kind", "type": "string", **field},
                    ]
                }
            },
        }
    )


SUGGESTED = {"options": ["leaf", "root"]}
ALLOWED = {"constraints": {"enum": ["leaf", "root"]}}


def test_the_allowed_values_are_the_enum_alone() -> None:
    assert FieldSpec(name="f", type="string", options=["a"]).allowed_values() is None
    both = FieldSpec(
        name="f", type="string", options=["a"], constraints={"enum": ["b"]}
    )
    assert both.allowed_values() == ["b"]


def test_describe_tells_suggestions_from_allowed_values() -> None:
    both = FieldSpec(
        name="f", type="string", options=["a"], constraints={"enum": ["b"]}
    )

    described = both.describe()

    assert described["options"] == ["a"]
    assert described["allowed_values"] == ["b"]


def test_a_value_outside_the_suggestions_is_valid() -> None:
    client = MetaseedClient.from_spec(_spec(SUGGESTED))
    client.create_entity("Thing", {"code": "T1", "kind": "stem"}, skip_validation=True)

    assert client.validate().issues == []


def test_a_linkml_enum_range_is_a_closed_list() -> None:
    """A schema written by LinkML's own tools: the enum range, no annotation."""
    schema = to_linkml(_spec(ALLOWED))
    schema["classes"]["Thing"]["attributes"]["kind"].pop("annotations", None)

    field = from_linkml(schema).entities["Thing"].fields[1]

    assert field.constraints is not None and field.constraints.enum == ["leaf", "root"]
    assert field.options is None


def test_suggestions_are_not_exported_as_a_linkml_enum() -> None:
    schema = to_linkml(_spec(SUGGESTED))

    slot = schema["classes"]["Thing"]["attributes"]["kind"]
    assert slot["range"] == "string"
    assert from_linkml(schema).entities["Thing"].fields[1].options == ["leaf", "root"]


def test_rembis_five_lists_stay_suggestions() -> None:
    """REMBI 1.5 was written with ``options`` (#338); converting the shipped
    profiles to LinkML (#477) wrote them as enum ranges, which now read as
    allowed values. They are suggestions again, so the licence is offered,
    not enforced."""
    spec = builtin_only_loader().load_profile("1.5", "rembi")
    licence = next(f for f in spec.get_entity("Study").fields if f.name == "license")

    assert licence.options == ["CC0", "CC BY 4.0"]
    assert licence.allowed_values() is None


def test_the_heading_note_says_suggested() -> None:
    note = heading_note("kind", _spec(SUGGESTED).entities["Thing"].fields[1], [])

    assert "Suggested values: leaf, root" in note
    assert "Allowed values" not in note


def test_changing_suggestions_is_compatible() -> None:
    old = _spec(SUGGESTED)
    new = _spec({"options": ["leaf", "root", "stem"]})

    kinds = {change.kind for change in compare_specs(old, new).changes}

    assert kinds == {ChangeKind.FIELD_METADATA_CHANGED}


def _validation(field: dict[str, Any]) -> Any:
    client = MetaseedClient.from_spec(_spec(field))
    client.create_entity("Thing", {"code": "T1", "kind": "leaf"})
    sheet = build_workbook_from_facade(client._graph)["Thing"]
    headers = [cell.value for cell in sheet[1]]
    column = sheet.cell(row=2, column=headers.index("kind") + 1).column_letter
    return next(
        v
        for v in sheet.data_validations.dataValidation
        if str(v.sqref).startswith(f"{column}2:")
    )


def test_a_workbook_column_of_suggestions_accepts_any_value() -> None:
    assert _validation(SUGGESTED).showErrorMessage is False
    assert _validation(ALLOWED).showErrorMessage is True
