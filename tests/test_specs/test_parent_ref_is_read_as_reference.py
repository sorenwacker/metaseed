"""A field's former ``parent_ref`` is read as its ``reference`` (#877).

``parent_ref`` was a second name for ``reference`` that nothing read. It is no
longer part of the profile format; a profile or draft saved with it still
loads, and is saved without it.
"""

from __future__ import annotations

from metaseed.specs.schema import FieldSpec


def test_a_field_saved_with_parent_ref_names_its_parent_by_reference() -> None:
    field = FieldSpec.model_validate(
        {"name": "project_id", "type": "string", "parent_ref": "Project.identifier"}
    )

    assert field.reference == "Project.identifier"
    assert "parent_ref" not in field.model_dump()
