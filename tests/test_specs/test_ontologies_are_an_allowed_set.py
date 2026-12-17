"""A field's ontologies limit what the term check accepts, so narrowing them breaks (#778).

``check_term`` accepts a value of an ``ontology_term`` field only from the
ontologies the field names. The comparator filed ``ontologies`` with the
cosmetic attributes, so removing one, which rejects terms that were valid,
passed ``save_spec``'s version check as a minor change.
"""

from __future__ import annotations

from typing import Any

import pytest

from metaseed.specs.compare import Compatibility, compare_specs, required_bump
from metaseed.specs.schema import ProfileSpec


def _spec(ontologies: list[str] | None) -> ProfileSpec:
    organ: dict[str, Any] = {"name": "organ", "type": "ontology_term"}
    if ontologies is not None:
        organ["ontologies"] = ontologies
    return ProfileSpec.model_validate(
        {
            "name": "test-ontologies",
            "version": "1.0",
            "root_entity": "S",
            "entities": {
                "S": {
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True},
                        organ,
                    ]
                }
            },
        }
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [(["po", "uberon"], ["po"]), (None, ["po"]), ([], ["po"])],
    ids=["one-removed", "introduced", "introduced-from-empty"],
)
def test_narrowing_a_fields_ontologies_is_breaking(
    old: list[str] | None, new: list[str]
) -> None:
    changes = compare_specs(_spec(old), _spec(new)).changes

    assert [(c.kind, c.compatibility) for c in changes] == [
        ("ontologies_narrowed", Compatibility.BREAKING)
    ]
    assert required_bump(_spec(old), _spec(new)) == "major"


@pytest.mark.parametrize(
    ("old", "new"),
    [(["po"], ["po", "uberon"]), (["po"], None), (["po"], [])],
    ids=["one-added", "dropped", "emptied"],
)
def test_widening_a_fields_ontologies_is_compatible(
    old: list[str], new: list[str] | None
) -> None:
    changes = compare_specs(_spec(old), _spec(new)).changes

    assert [(c.kind, c.compatibility) for c in changes] == [
        ("ontologies_widened", Compatibility.COMPATIBLE)
    ]


def test_ontology_ids_differing_only_in_case_are_no_change() -> None:
    """The term check lowers the ids, so ``PO`` and ``po`` name one ontology."""
    assert compare_specs(_spec(["PO", "UBERON"]), _spec(["uberon", "po"])).changes == []
