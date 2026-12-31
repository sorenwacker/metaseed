"""The records a dataset validation reads and produces.

Split from :mod:`metaseed.validators.dataset`, which holds the validator itself:
its result, the identifiers one run has seen, the reference fields it checks,
and how a stored reference value is read.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple, Self

from metaseed.specs.schema import ProfileSpec, applies_to_entity
from metaseed.validators.base import ValidationError


class _ReferenceFieldDef(NamedTuple):
    """A declared reference, resolved for dataset-level checking.

    Attributes:
        name: The field holding the value.
        target: The ``Entity.field`` it names.
        external: Whether the target may live outside this dataset. An external
            value that happens to name a record here is still checked; one that
            does not is reported as *not checked* rather than as broken.
    """

    name: str
    target: str
    external: bool = False
    rule: str = "reference_integrity"
    message: str | None = None


def reference_rules_for(
    profile_spec: ProfileSpec | None, entity_name: str
) -> list[_ReferenceFieldDef]:
    """The references a profile declares as validation rules for one entity.

    A ``type: reference`` rule (or an untyped one with ``reference``) says the
    same as a field's own ``reference``: the field's value names a record. It
    was parsed and never run, so a Reference Integrity rule built in the
    Builder caught nothing; it is now one more declared reference, under the
    rule's name and message.

    Args:
        profile_spec: The loaded profile, or ``None`` when it could not be
            loaded, which declares nothing.
        entity_name: The entity whose records the references are read from.

    Returns:
        The reference each rule covering the entity declares.
    """
    if not profile_spec:
        return []
    return [
        _ReferenceFieldDef(
            name=rule.field,
            target=rule.reference,
            rule=rule.name,
            message=rule.message,
        )
        for rule in profile_spec.validation_rules
        if (rule.type == "reference" or (rule.type is None and rule.reference))
        and rule.field
        and rule.reference
        and applies_to_entity(rule.applies_to, entity_name)
    ]


@dataclass
class DatasetValidationResult:
    """Result of dataset validation.

    Attributes:
        errors: List of validation errors.
        warnings: List of validation warnings.
        entity_counts: Count of entities by type.
        files_checked: List of files that were validated.
        records: Each readable file's document and entity type (as the
            profile names it).
    """

    errors: list[ValidationError] = field(default_factory=list)
    warnings: list[ValidationError] = field(default_factory=list)
    entity_counts: dict[str, int] = field(default_factory=dict)
    files_checked: list[Path] = field(default_factory=list)
    records: list[tuple[dict[str, Any], str]] = field(default_factory=list, repr=False)
    """Each readable file's document and entity type as the profile names it, for checks that need the records."""

    @property
    def is_valid(self: Self) -> bool:
        """Return True if no errors were found.

        Counts both kinds. Deliberately unchanged: making it ignore
        completeness errors would turn every dataset with an unfilled required
        field from invalid into valid, which is a policy decision for whoever
        owns the data, not a side effect of classifying rules.
        """
        return len(self.errors) == 0

    @property
    def wrong_values(self: Self) -> list[ValidationError]:
        """The errors saying something supplied is wrong.

        True now and still true tomorrow: a term from the wrong ontology, an
        inverted range, an identifier that does not match its profile's
        pattern. A consumer enforcing a specification on every write blocks on
        these.
        """
        return [e for e in self.errors if e.blocks]

    @property
    def unfinished(self: Self) -> list[ValidationError]:
        """The errors saying something is absent or insufficient.

        A required field not filled in, a list short of its minimum. True of
        every dataset at the moment it is created, so a consumer that blocks on
        these cannot create anything (#246); report them, and let the person
        keep working.
        """
        return [e for e in self.errors if not e.blocks]

    def merge(self: Self, other: DatasetValidationResult) -> None:
        """Merge another result into this one.

        Args:
            other: The result to merge.
        """
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.files_checked.extend(other.files_checked)
        for entity_type, count in other.entity_counts.items():
            self.entity_counts[entity_type] = (
                self.entity_counts.get(entity_type, 0) + count
            )


class IdRegistry:
    """Tracks entity IDs for reference validation.

    Used to collect all IDs in a first pass, then validate references
    in a second pass.

    Example:
        >>> registry = IdRegistry()
        >>> registry.register("study", "STU001")
        >>> registry.exists("study", "STU001")
        True
        >>> registry.exists("study", "STU999")
        False
    """

    def __init__(self: Self) -> None:
        """Initialize an empty ID registry."""
        self._ids: dict[str, set[str]] = {}

    def register(self: Self, entity_type: str, entity_id: str) -> None:
        """Register an entity ID.

        Args:
            entity_type: The type of entity (e.g., "study", "observation_unit").
            entity_id: The unique ID of the entity.
        """
        if entity_type not in self._ids:
            self._ids[entity_type] = set()
        self._ids[entity_type].add(entity_id)

    def exists(self: Self, entity_type: str, entity_id: str) -> bool:
        """Check if an entity ID exists.

        Args:
            entity_type: The type of entity.
            entity_id: The ID to check.

        Returns:
            True if the ID exists for the given entity type.
        """
        return entity_id in self._ids.get(entity_type, set())


def _referenced_ids(value: Any) -> list[str]:
    """The identifiers a reference field names, if any.

    A reference field does not always hold one string. It can hold several — a
    study naming its contacts — and it can hold the child itself, embedded,
    which is how every nested document is written. Both were passed straight to
    a set lookup, so validating the shipped ISA and MIAPPE examples raised
    ``TypeError: unhashable type`` and no dataset shaped like them could be
    validated at all.

    An embedded object is not a dangling reference: the entity is right there.
    It is checked in its own right when the walk reaches it, so nothing is lost
    by skipping it here.
    """
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []
