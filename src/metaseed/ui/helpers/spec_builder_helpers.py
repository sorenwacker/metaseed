"""Spec builder helpers (compatibility shim).

The spec authoring logic now lives in :mod:`metaseed.specs.builder` and the
persistence logic in :mod:`metaseed.specs.persistence`. This module re-exports
the functions the UI has historically imported so existing call sites keep
working, while delegating to the shared engine.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from metaseed.specs.builder import (
    SpecBuilder,
    validate_entity_name,
    validate_field_name,
)
from metaseed.specs.persistence import (
    delete_user_spec,
    get_custom_specs_dir,
    list_available_templates,
    list_user_specs,
    save_spec,
)

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec

__all__ = [
    "clone_spec",
    "create_empty_spec",
    "delete_user_spec",
    "get_custom_specs_dir",
    "list_available_templates",
    "list_user_specs",
    "save_spec",
    "spec_to_yaml",
    "validate_entity_name",
    "validate_field_name",
]


def create_empty_spec() -> ProfileSpec:
    """Create a new empty ProfileSpec scaffold."""
    return SpecBuilder.empty("", "0.1").spec


def clone_spec(profile: str, version: str) -> ProfileSpec:
    """Deep copy an existing spec for use as a template.

    Raises:
        ValueError: If the profile/version cannot be loaded.
    """
    return SpecBuilder.from_template(profile, version).spec


def spec_to_yaml(spec: ProfileSpec) -> str:
    """Convert a ProfileSpec to a YAML string."""
    return SpecBuilder.from_spec(spec).to_yaml()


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
