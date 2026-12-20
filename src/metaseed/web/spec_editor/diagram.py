"""What the Spec Builder's entity diagram draws, for the page and the refresh route."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec

#: The keys of a field's description the Spec Builder's diagram draws from.
DIAGRAM_FIELD_KEYS = ("name", "type", "required", "items", "reference")


def diagram_entities(spec: ProfileSpec) -> dict[str, dict[str, Any]]:
    """The entities the Spec Builder's diagram draws, by name.

    The page renders it and the refresh route returns it, so the two cannot
    disagree; each field is a subset of :meth:`FieldSpec.describe` (#750).

    Args:
        spec: The specification being built.

    Returns:
        Per entity its ``ontology_term``, ``description`` and ``fields``.
    """
    return {
        name: {
            "ontology_term": entity.ontology_term,
            "description": entity.description or "",
            "fields": [
                {key: described.get(key) for key in DIAGRAM_FIELD_KEYS}
                for described in (f.describe() for f in entity.fields)
            ],
        }
        for name, entity in spec.entities.items()
    }
