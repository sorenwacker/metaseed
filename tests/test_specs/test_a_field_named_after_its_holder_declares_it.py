"""A field named after the type its entity is nested under declares the reference (#878).

Every part of the parent-link rule (#879) reads a field's ``reference``, never
its name: a ``study_id`` that declares none is typed, never set from the Study
that holds the record, and never checked. The name is the convention the Spec
Builder writes a back-reference under, so a shipped field carrying it without
the reference is a declaration left out, unless it is the record's own
identifier (REMBI's ``FileLevelMetadata.annotation_id``).
"""

from __future__ import annotations

import pytest

from metaseed.specs.schema import identifying_field
from metaseed.utils.text import to_snake_case
from tests.builtin_specs import builtin_only_loader
from tests.test_examples import shipped_profile_versions


@pytest.mark.parametrize("profile,version", shipped_profile_versions())
def test_a_field_named_after_its_holder_declares_the_reference(
    profile: str, version: str
) -> None:
    spec = builtin_only_loader(profile).load_profile(version, profile)
    undeclared = []
    for holder_name, holder in spec.entities.items():
        for nesting in holder.fields:
            child = spec.entities.get(nesting.items or "")
            if child is None:
                continue
            own = identifying_field(child.fields)
            named = f"{to_snake_case(holder_name)}_id"
            undeclared += [
                f"{nesting.items}.{field.name} (under {holder_name}.{nesting.name})"
                for field in child.fields
                if field.name == named and not field.reference and field is not own
            ]
    assert not undeclared, f"{profile} {version}: no reference on {undeclared}"
