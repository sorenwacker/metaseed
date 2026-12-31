"""Map a flat field form to the attributes of a :class:`FieldSpec`.

This is the single source of truth for turning the raw values a field editor
collects (all strings/booleans) into a populated ``FieldSpec`` -- every attribute
including the spec_version 0.6 markers (``owns``, ``is_identifier``, ``is_label``,
``tier``, ``label``, ``unit``, ``example``, ``options``, ``isa_tag``) and the
``Constraints``.

It is pure (no I/O) and is meant to be shared by every field editor -- the
built-in spec builder UI, the metaseed-hub spec builder, and the MCP
``spec_add_field`` / ``spec_update_field`` tools -- so the mapping cannot drift
between them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, cast

from metaseed.specs.schema import Constraints, FieldType

_TIERS: tuple[str, ...] = ("required", "recommended", "optional")


def values_per_line(text: str) -> list[str] | None:
    """The values typed one per line in a box of the Builder, or ``None``.

    Suggested and allowed values are both typed this way, so a value may hold
    a comma (*Tanzania, United Republic of*): Suggested Values was split at
    commas while Allowed Values was split at lines (docs/guides/spec-builder.md,
    *Constraints*).

    Args:
        text: The box's text.

    Returns:
        Each non-blank line, stripped; ``None`` when there is none.
    """
    return [v.strip() for v in text.splitlines() if v.strip()] or None


Tier = Literal["required", "recommended", "optional"]


@dataclass
class FieldForm:
    """Raw field-editor input, normalized into a :class:`FieldSpec`.

    Every value is the raw form input (string or checkbox boolean); normalization
    (trimming, splitting lists, dropping empties, coercing constraint numbers)
    happens in :meth:`attributes`.
    """

    name: str
    field_type: str = "string"
    required: bool = False
    description: str = ""
    ontology_term: str = ""
    ontologies: str = ""  # comma/newline-separated
    within: str = ""
    codename: str = ""
    items: str = ""
    unique_within: str = ""
    reference: str = ""
    reference_scope: str = ""
    # Constraints
    pattern: str = ""
    min_length: str = ""
    max_length: str = ""
    minimum: str = ""
    maximum: str = ""
    min_items: str = ""
    max_items: str = ""
    enum_values: str = ""  # one per line
    # spec_version 0.6 markers
    owns: bool = False
    is_identifier: bool = False
    is_label: bool = False
    tier: str = ""
    isa_tag: str = ""
    label: str = ""
    unit: str = ""
    example: str = ""
    options: str = ""  # one per line
    dcat: str = ""  # DCAT/DCAT-AP property, root entity only

    def build_constraints(self) -> Constraints | None:
        """Return a ``Constraints`` from the constraint inputs, or None if none set.

        Raises:
            ValueError: A number cannot be read; the message names the input.
                Dropping it instead cleared the constraint without a word.
        """
        constraints = Constraints(
            pattern=self.pattern.strip() or None,
            min_length=parse_whole_number(self.min_length, "Minimum length"),
            max_length=parse_whole_number(self.max_length, "Maximum length"),
            minimum=parse_number(self.minimum, "Minimum"),
            maximum=parse_number(self.maximum, "Maximum"),
            min_items=parse_whole_number(self.min_items, "Minimum items"),
            max_items=parse_whole_number(self.max_items, "Maximum items"),
            enum=values_per_line(self.enum_values),
        )
        if constraints == Constraints():
            return None
        return constraints

    def _tier(self) -> Tier | None:
        value = self.tier.strip()
        return cast("Tier | None", value if value in _TIERS else None)

    def attributes(self) -> dict[str, Any]:
        """Every ``FieldSpec`` attribute the form sets, for ``SpecBuilder.update_field``.

        The editor posts every input on each save, so an empty one means
        cleared, not unchanged: booleans off and empty strings normalize to
        ``None``, which ``update_field`` writes over the stored value and
        serialization then drops. The builder validates the result; this only
        maps it (#717).

        Raises:
            ValueError: The field type is not one of :class:`FieldType`, or
                a number cannot be read.
        """
        # "dataset" is what an absent key already means, so it is not written
        # back: the content hash must not record which way it was said.
        scope = self.reference_scope.strip()
        return {
            "name": self.name.strip(),
            "type": FieldType(self.field_type),
            "required": self.required,
            "description": self.description.strip(),
            "ontology_term": self.ontology_term.strip() or None,
            "ontologies": [
                o.strip()
                for o in self.ontologies.replace("\n", ",").split(",")
                if o.strip()
            ]
            or None,
            "within": self.within.strip() or None,
            "codename": self.codename.strip() or None,
            "items": self.items.strip() or None,
            "unique_within": self.unique_within.strip() or None,
            "reference": self.reference.strip() or None,
            "reference_scope": scope if scope == "external" else None,
            "constraints": self.build_constraints(),
            "owns": self.owns or None,
            "is_identifier": self.is_identifier or None,
            "is_label": self.is_label or None,
            "tier": self._tier(),
            "isa_tag": self.isa_tag.strip() or None,
            "label": self.label.strip() or None,
            "unit": self.unit.strip() or None,
            "example": self.example.strip() or None,
            "options": values_per_line(self.options),
            "dcat": self.dcat.strip() or None,
        }


def parse_whole_number(value: str, label: str) -> int | None:
    """Parse an optional whole number from a form, None for a blank input.

    Shared by the field and the rule editor, so both name a typo the same way.

    Raises:
        ValueError: The input is not a whole number.
    """
    value = value.strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"{label} must be a whole number") from None


def parse_number(value: str, label: str) -> float | None:
    """Parse an optional number from a form, None for a blank input.

    Shared by the field and the rule editor, so both name a typo the same way.

    Raises:
        ValueError: The input is not a number.
    """
    value = value.strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        raise ValueError(f"{label} must be a number") from None
