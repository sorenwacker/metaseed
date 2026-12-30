"""Classify what changed between two versions of a profile spec.

Answers the question a version number claims to answer but cannot enforce: is
this change breaking? A change is **breaking** when a dataset that validated
under the old spec may fail under the new one, and **compatible** otherwise.
:func:`required_bump` turns that into the ``MAJOR``/``MINOR``/``PATCH`` decision described
in :mod:`metaseed.specs.versioning`.

Three rules resolve what inspection cannot decide, all erring toward breaking:

* A changed ``pattern`` counts as tightened -- whether one regex accepts a
  superset of another is not decidable here.
* An introduced bound or enum counts as tightened -- going from unconstrained to
  constrained can only reject values that previously passed.
* A field attribute outside the recognized cosmetic set counts as breaking, so
  an attribute added to the spec format in a future ``spec_version`` is flagged
  until it is classified deliberately, rather than passing silently.

This is not :mod:`metaseed.specs.merge.comparator`, which diffs *different*
profiles to find overlap for merging. This module diffs two versions of the
*same* profile to decide compatibility.

See `docs/api/schema-specs.md#profile-versioning`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel

from metaseed.specs.predicates import render_predicate
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    ProfileSpec,
    identifying_field,
)
from metaseed.wording import count_of

if TYPE_CHECKING:
    from collections.abc import Iterator

    from metaseed.specs.schema import Constraints, ValidationRuleSpec

BumpLevel = Literal["major", "minor", "patch", "none"]
"""The version bump a set of changes requires."""


class Compatibility(StrEnum):
    """Whether a change can invalidate data that was valid before."""

    BREAKING = "breaking"
    COMPATIBLE = "compatible"


class ChangeKind(StrEnum):
    """The classified kinds of difference between two specs."""

    ROOT_ENTITY_CHANGED = "root_entity_changed"
    PROFILE_METADATA_CHANGED = "profile_metadata_changed"

    ENTITY_REMOVED = "entity_removed"
    ENTITY_ADDED = "entity_added"
    ENTITY_METADATA_CHANGED = "entity_metadata_changed"
    IDENTIFIER_CHANGED = "identifier_changed"
    IDENTIFIER_DECLARED = "identifier_declared"

    FIELD_REMOVED = "field_removed"
    REQUIRED_FIELD_ADDED = "required_field_added"
    OPTIONAL_FIELD_ADDED = "optional_field_added"
    FIELDS_REORDERED = "fields_reordered"

    FIELD_BECAME_REQUIRED = "field_became_required"
    FIELD_BECAME_OPTIONAL = "field_became_optional"
    FIELD_TYPE_CHANGED = "field_type_changed"
    NESTING_RETARGETED = "nesting_retargeted"
    NESTING_REMOVED = "nesting_removed"
    FIELD_METADATA_CHANGED = "field_metadata_changed"
    FIELD_CHANGED = "field_changed"

    ENUM_NARROWED = "enum_narrowed"
    ENUM_WIDENED = "enum_widened"
    ONTOLOGIES_NARROWED = "ontologies_narrowed"
    ONTOLOGIES_WIDENED = "ontologies_widened"
    CONSTRAINT_TIGHTENED = "constraint_tightened"
    CONSTRAINT_LOOSENED = "constraint_loosened"
    PATTERN_TIGHTENED = "pattern_tightened"
    PATTERN_RELAXED = "pattern_relaxed"

    VALIDATION_RULE_ADDED = "validation_rule_added"
    VALIDATION_RULE_REMOVED = "validation_rule_removed"
    VALIDATION_RULE_CHANGED = "validation_rule_changed"

    RULE_PREDICATE_ADDED = "rule_predicate_added"
    RULE_PREDICATE_NARROWED_COUNT = "rule_predicate_narrowed_count"
    RULE_PREDICATE_CHANGED = "rule_predicate_changed"
    RULE_PREDICATE_REMOVED = "rule_predicate_removed"


COMPATIBILITY_BY_KIND: dict[ChangeKind, Compatibility] = {
    ChangeKind.ROOT_ENTITY_CHANGED: Compatibility.BREAKING,
    ChangeKind.PROFILE_METADATA_CHANGED: Compatibility.COMPATIBLE,
    ChangeKind.ENTITY_REMOVED: Compatibility.BREAKING,
    ChangeKind.ENTITY_ADDED: Compatibility.COMPATIBLE,
    ChangeKind.ENTITY_METADATA_CHANGED: Compatibility.COMPATIBLE,
    ChangeKind.IDENTIFIER_CHANGED: Compatibility.BREAKING,
    ChangeKind.IDENTIFIER_DECLARED: Compatibility.COMPATIBLE,
    ChangeKind.FIELD_REMOVED: Compatibility.BREAKING,
    ChangeKind.REQUIRED_FIELD_ADDED: Compatibility.BREAKING,
    ChangeKind.OPTIONAL_FIELD_ADDED: Compatibility.COMPATIBLE,
    ChangeKind.FIELDS_REORDERED: Compatibility.COMPATIBLE,
    ChangeKind.FIELD_BECAME_REQUIRED: Compatibility.BREAKING,
    ChangeKind.FIELD_BECAME_OPTIONAL: Compatibility.COMPATIBLE,
    ChangeKind.FIELD_TYPE_CHANGED: Compatibility.BREAKING,
    ChangeKind.NESTING_RETARGETED: Compatibility.BREAKING,
    ChangeKind.NESTING_REMOVED: Compatibility.BREAKING,
    ChangeKind.FIELD_METADATA_CHANGED: Compatibility.COMPATIBLE,
    ChangeKind.FIELD_CHANGED: Compatibility.BREAKING,
    ChangeKind.ENUM_NARROWED: Compatibility.BREAKING,
    ChangeKind.ENUM_WIDENED: Compatibility.COMPATIBLE,
    ChangeKind.ONTOLOGIES_NARROWED: Compatibility.BREAKING,
    ChangeKind.ONTOLOGIES_WIDENED: Compatibility.COMPATIBLE,
    ChangeKind.CONSTRAINT_TIGHTENED: Compatibility.BREAKING,
    ChangeKind.CONSTRAINT_LOOSENED: Compatibility.COMPATIBLE,
    ChangeKind.PATTERN_TIGHTENED: Compatibility.BREAKING,
    ChangeKind.PATTERN_RELAXED: Compatibility.COMPATIBLE,
    ChangeKind.VALIDATION_RULE_ADDED: Compatibility.BREAKING,
    ChangeKind.VALIDATION_RULE_REMOVED: Compatibility.COMPATIBLE,
    ChangeKind.VALIDATION_RULE_CHANGED: Compatibility.BREAKING,
    ChangeKind.RULE_PREDICATE_ADDED: Compatibility.COMPATIBLE,
    ChangeKind.RULE_PREDICATE_NARROWED_COUNT: Compatibility.BREAKING,
    ChangeKind.RULE_PREDICATE_CHANGED: Compatibility.BREAKING,
    ChangeKind.RULE_PREDICATE_REMOVED: Compatibility.BREAKING,
}
"""The classification table. Every :class:`ChangeKind` appears exactly once."""


_HANDLED_FIELD_ATTRIBUTES = frozenset(
    {"name", "type", "required", "items", "constraints", "is_identifier", "ontologies"}
)
"""Field attributes compared by dedicated rules below.

``is_identifier`` is compared per *entity* (:func:`_identifier_changes`): what a
consumer observes is which field the entity is keyed by, and comparing the marker
field-by-field made recording an existing inference a breaking change.
``ontologies`` is an allowed set like an enum (:func:`_ontologies_change`): the
term check accepts a value only from the ontologies its field names (#778).
"""

COSMETIC_FIELD_ATTRIBUTES = frozenset(
    {
        "codename",
        "description",
        "ontology_term",
        "dcat",
        "example",
        "is_label",
        "label",
        "options",
        "tier",
        "unit",
    }
)
"""Field attributes that cannot invalidate a dataset: documentation and display.

``options`` are suggestions, which nothing enforces (#776)."""

SEMANTIC_FIELD_ATTRIBUTES = (
    frozenset(FieldSpec.model_fields) - _HANDLED_FIELD_ATTRIBUTES
) - COSMETIC_FIELD_ATTRIBUTES
"""Field attributes with no dedicated rule, reported as breaking by default."""

EDITORIAL_ATTRIBUTES = frozenset({"description", "display_name", "label", "example"})
"""Attributes only a reader sees: changing them alone needs a PATCH bump.

The other cosmetic attributes (``ontology_term``, ``codename``, ``unit`` ...)
cannot invalidate a dataset either, but they change what an export emits or how
a record is labelled, so they need MINOR.
"""

_METADATA_KINDS = frozenset(
    {"field_metadata_changed", "entity_metadata_changed", "profile_metadata_changed"}
)

ENTITY_METADATA_ATTRIBUTES = tuple(
    sorted(frozenset(EntityDefSpec.model_fields) - {"fields"})
)
"""An entity's own attributes, every one but its fields: compared as metadata.

Read from the model, so an attribute added to the format is compared rather
than changing unseen (#836)."""

PROFILE_METADATA_ATTRIBUTES = tuple(
    sorted(
        frozenset(ProfileSpec.model_fields)
        # Each compared by a rule of its own.
        - {"entities", "validation_rules", "root_entity"}
        # The claim being checked, not the content (see compare_specs).
        - {"name", "version", "spec_version"}
    )
)
"""The profile's own attributes without a rule of their own: compared as
metadata. A hand-kept list left out ``seek`` (#836)."""
_LOWER_BOUNDS = ("minimum", "min_length", "min_items")
_UPPER_BOUNDS = ("maximum", "max_length", "max_items")


def _jsonable(value: Any) -> Any:
    """Reduce a value to JSON-safe primitives for :meth:`SpecChange.to_dict`."""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    return value


@dataclass(frozen=True)
class SpecChange:
    """One classified difference between two specs.

    Attributes:
        kind: What kind of difference this is.
        compatibility: Whether it can invalidate previously valid data.
        target: What it applies to -- ``"Entity"``, ``"Entity.field"``, the rule
            name, or the profile name.
        message: A one-line rendering, e.g. ``"Credit.person became required"``.
        old: The previous value, where one exists.
        new: The new value, where one exists.
        attribute: The attribute a metadata change concerns, e.g.
            ``"description"``; None for every other kind.
    """

    kind: ChangeKind
    compatibility: Compatibility
    target: str
    message: str
    old: Any = None
    new: Any = None
    attribute: str | None = None

    @property
    def metadata(self) -> bool:
        """Whether only an attribute that cannot invalidate a dataset changed.

        Descriptions, labels, examples, codenames, ontology terms and the
        other cosmetic attributes of a field, an entity or the profile.
        """
        return self.kind.value in _METADATA_KINDS

    @property
    def editorial(self) -> bool:
        """Whether only text a reader sees changed (see EDITORIAL_ATTRIBUTES)."""
        return self.metadata and self.attribute in EDITORIAL_ATTRIBUTES

    def __str__(self) -> str:
        """Render the change as its human-readable line."""
        return self.message

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict of this change."""
        return {
            "kind": self.kind.value,
            "compatibility": self.compatibility.value,
            "target": self.target,
            "message": self.message,
            "old": _jsonable(self.old),
            "new": _jsonable(self.new),
        }


@dataclass(frozen=True)
class SpecComparison:
    """The full result of comparing two specs.

    Iterating the comparison yields its changes, so
    ``for change in compare_specs(old, new)`` reads naturally.

    Attributes:
        old_version: ``version`` declared by the older spec.
        new_version: ``version`` declared by the newer spec.
        changes: Every classified change, in a stable order.
    """

    old_version: str
    new_version: str
    changes: tuple[SpecChange, ...]

    def __iter__(self) -> Iterator[SpecChange]:
        """Iterate the changes."""
        return iter(self.changes)

    def __len__(self) -> int:
        """The number of changes."""
        return len(self.changes)

    @property
    def breaking(self) -> tuple[SpecChange, ...]:
        """The changes that can invalidate previously valid data."""
        return tuple(
            c for c in self.changes if c.compatibility is Compatibility.BREAKING
        )

    @property
    def compatible(self) -> tuple[SpecChange, ...]:
        """The changes that cannot invalidate previously valid data."""
        return tuple(
            c for c in self.changes if c.compatibility is Compatibility.COMPATIBLE
        )

    @property
    def required_bump(self) -> BumpLevel:
        """The smallest honest version bump for these changes."""
        if self.breaking:
            return "major"
        if not self.changes:
            return "none"
        return "patch" if all(c.editorial for c in self.changes) else "minor"

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dict of the whole comparison."""
        return {
            "old_version": self.old_version,
            "new_version": self.new_version,
            "required_bump": self.required_bump,
            "changes": [c.to_dict() for c in self.changes],
            "breaking": [c.to_dict() for c in self.breaking],
            "compatible": [c.to_dict() for c in self.compatible],
        }


def _change(
    kind: ChangeKind,
    target: str,
    message: str,
    old: Any = None,
    new: Any = None,
    attribute: str | None = None,
) -> SpecChange:
    """Build a change, taking its classification from :data:`COMPATIBILITY_BY_KIND`."""
    return SpecChange(
        kind=kind,
        compatibility=COMPATIBILITY_BY_KIND[kind],
        target=target,
        message=message,
        old=old,
        new=new,
        attribute=attribute,
    )


# ----------------------------------------------------------------------
# Constraints
# ----------------------------------------------------------------------
def _allowed_set_change(
    target: str,
    old: list[str] | None,
    new: list[str] | None,
    *,
    narrowed: ChangeKind,
    widened: ChangeKind,
    noun: str,
) -> SpecChange | None:
    """Classify a change to a set of allowed values, where no set allows anything.

    Introducing the set or removing a member can only reject values that
    passed, so it is ``narrowed``; dropping the set or adding a member can only
    accept more, so it is ``widened``. Order is not a change.

    Args:
        target: ``Entity.field`` the set belongs to.
        old: The set before; ``None`` or empty means unrestricted.
        new: The set after.
        narrowed: The kind reported when ``new`` rejects something ``old`` allowed.
        widened: The kind reported otherwise.
        noun: What the set is called in the change's description.

    Returns:
        The change, or ``None`` when both name the same set.
    """
    if set(old or ()) == set(new or ()):
        return None
    if not new:
        return _change(widened, target, f"{target} {noun} constraint removed", old, new)
    if not old:
        listed = ", ".join(sorted(new))
        return _change(
            narrowed,
            target,
            f"{target} restricted to an {noun} of {count_of(len(new), 'value')}: {listed}",
            old,
            new,
        )
    removed = sorted(set(old) - set(new))
    if removed:
        return _change(
            narrowed,
            target,
            f"{target} {noun} no longer accepts: {', '.join(removed)}",
            old,
            new,
        )
    added = ", ".join(sorted(set(new) - set(old)))
    return _change(
        widened, target, f"{target} {noun} now also accepts: {added}", old, new
    )


def _enum_change(
    target: str, old: list[str] | None, new: list[str] | None
) -> SpecChange | None:
    """Classify a change to a field's allowed-value set."""
    return _allowed_set_change(
        target,
        old,
        new,
        narrowed=ChangeKind.ENUM_NARROWED,
        widened=ChangeKind.ENUM_WIDENED,
        noun="enum",
    )


def _ontologies_change(
    target: str, old: FieldSpec, new: FieldSpec
) -> SpecChange | None:
    """Classify a change to the ontologies a field's terms may come from (#778).

    Ids are compared lower-cased, as :func:`metaseed.services.term_check.check_term`
    reads them, so ``PO`` and ``po`` are one ontology.
    """

    def lowered(ontologies: list[str] | None) -> list[str] | None:
        return [o.lower() for o in ontologies] if ontologies else None

    return _allowed_set_change(
        target,
        lowered(old.ontologies),
        lowered(new.ontologies),
        narrowed=ChangeKind.ONTOLOGIES_NARROWED,
        widened=ChangeKind.ONTOLOGIES_WIDENED,
        noun="ontologies",
    )


def _pattern_change(target: str, old: str | None, new: str | None) -> SpecChange | None:
    """Classify a change to a field's regex pattern.

    Any pattern that changes but stays set is reported as tightened: regex
    containment is not decidable here, so the conservative reading applies.
    """
    if old == new:
        return None
    if new is None:
        return _change(
            ChangeKind.PATTERN_RELAXED, target, f"{target} pattern removed", old, new
        )
    detail = f"added: {new}" if old is None else f"changed from {old} to {new}"
    return _change(
        ChangeKind.PATTERN_TIGHTENED, target, f"{target} pattern {detail}", old, new
    )


def _bound_change(target: str, name: str, old: Any, new: Any) -> SpecChange | None:
    """Classify a change to one numeric/length/cardinality bound."""
    if old == new:
        return None
    if new is None:
        tightened = False
    elif old is None:
        tightened = True
    elif name in _LOWER_BOUNDS:
        tightened = new > old
    else:
        tightened = new < old

    kind = (
        ChangeKind.CONSTRAINT_TIGHTENED if tightened else ChangeKind.CONSTRAINT_LOOSENED
    )
    verb = "tightened" if tightened else "loosened"
    shown_old = "unset" if old is None else old
    shown_new = "unset" if new is None else new
    return _change(
        kind,
        target,
        f"{target} {name} {verb} from {shown_old} to {shown_new}",
        old,
        new,
    )


def _constraint_changes(
    target: str, old: Constraints | None, new: Constraints | None
) -> list[SpecChange]:
    """Classify every difference between two constraint blocks."""
    found: list[SpecChange] = []
    enum = _enum_change(target, old.enum if old else None, new.enum if new else None)
    if enum is not None:
        found.append(enum)
    pattern = _pattern_change(
        target, old.pattern if old else None, new.pattern if new else None
    )
    if pattern is not None:
        found.append(pattern)
    for name in (*_LOWER_BOUNDS, *_UPPER_BOUNDS):
        bound = _bound_change(
            target,
            name,
            getattr(old, name) if old else None,
            getattr(new, name) if new else None,
        )
        if bound is not None:
            found.append(bound)
    return found


# ----------------------------------------------------------------------
# Fields
# ----------------------------------------------------------------------
def _requirement_change(
    target: str, old: FieldSpec, new: FieldSpec
) -> SpecChange | None:
    """Classify a change to whether the field must be present."""
    if old.required == new.required:
        return None
    kind = (
        ChangeKind.FIELD_BECAME_REQUIRED
        if new.required
        else ChangeKind.FIELD_BECAME_OPTIONAL
    )
    state = "required" if new.required else "optional"
    return _change(kind, target, f"{target} became {state}", old.required, new.required)


def _type_change(target: str, old: FieldSpec, new: FieldSpec) -> SpecChange | None:
    """Classify a change to the field's data type."""
    if old.type == new.type:
        return None
    return _change(
        ChangeKind.FIELD_TYPE_CHANGED,
        target,
        f"{target} type changed from {old.type.value} to {new.type.value}",
        old.type,
        new.type,
    )


def _items_change(target: str, old: FieldSpec, new: FieldSpec) -> SpecChange | None:
    """Classify a change to the nesting link a list/entity field declares."""
    if old.items == new.items:
        return None
    if new.items is None:
        return _change(
            ChangeKind.NESTING_REMOVED,
            target,
            f"{target} no longer nests {old.items}",
            old.items,
            new.items,
        )
    source = old.items if old.items is not None else "nothing"
    return _change(
        ChangeKind.NESTING_RETARGETED,
        target,
        f"{target} items retargeted from {source} to {new.items}",
        old.items,
        new.items,
    )


def _attribute_changes(target: str, old: FieldSpec, new: FieldSpec) -> list[SpecChange]:
    """Classify differences in attributes without a dedicated rule."""
    found: list[SpecChange] = []
    for name in sorted(COSMETIC_FIELD_ATTRIBUTES):
        before, after = getattr(old, name), getattr(new, name)
        if before != after:
            found.append(
                _change(
                    ChangeKind.FIELD_METADATA_CHANGED,
                    target,
                    f"{target} {name} changed",
                    before,
                    after,
                    attribute=name,
                )
            )
    for name in sorted(SEMANTIC_FIELD_ATTRIBUTES):
        before, after = getattr(old, name), getattr(new, name)
        if before != after:
            found.append(
                _change(
                    ChangeKind.FIELD_CHANGED,
                    target,
                    f"{target} {name} changed from {before!r} to {after!r}",
                    before,
                    after,
                )
            )
    return found


def _field_changes(target: str, old: FieldSpec, new: FieldSpec) -> list[SpecChange]:
    """Classify every difference between two versions of one field."""
    found = [
        change
        for change in (
            _requirement_change(target, old, new),
            _type_change(target, old, new),
            _items_change(target, old, new),
            _ontologies_change(target, old, new),
        )
        if change is not None
    ]
    found.extend(_constraint_changes(target, old.constraints, new.constraints))
    found.extend(_attribute_changes(target, old, new))
    return found


def _field_set_changes(
    entity: str, old: EntityDefSpec, new: EntityDefSpec
) -> list[SpecChange]:
    """Classify fields removed, added, reordered, and edited within one entity."""
    old_fields = {f.name: f for f in old.fields}
    new_fields = {f.name: f for f in new.fields}
    found: list[SpecChange] = []

    found.extend(
        _change(
            ChangeKind.FIELD_REMOVED,
            f"{entity}.{name}",
            f"{entity}.{name} was removed",
            old_fields[name],
        )
        for name in (n for n in old_fields if n not in new_fields)
    )
    for name in (n for n in new_fields if n not in old_fields):
        field = new_fields[name]
        kind = (
            ChangeKind.REQUIRED_FIELD_ADDED
            if field.required
            else ChangeKind.OPTIONAL_FIELD_ADDED
        )
        state = "required" if field.required else "optional"
        found.append(
            _change(
                kind,
                f"{entity}.{name}",
                f"{entity}.{name} was added as a{'' if field.required else 'n'} "
                f"{state} field",
                None,
                field,
            )
        )

    kept_old = [n for n in old_fields if n in new_fields]
    kept_new = [n for n in new_fields if n in old_fields]
    if kept_old != kept_new:
        found.append(
            _change(
                ChangeKind.FIELDS_REORDERED,
                entity,
                f"{entity} fields were reordered",
                kept_old,
                kept_new,
            )
        )

    for name in kept_new:
        found.extend(
            _field_changes(f"{entity}.{name}", old_fields[name], new_fields[name])
        )
    return found


# ----------------------------------------------------------------------
# Entities, rules, profile
# ----------------------------------------------------------------------
def _entity_metadata_changes(
    entity: str, old: EntityDefSpec, new: EntityDefSpec
) -> list[SpecChange]:
    """Classify differences in an entity's own (non-field) attributes."""
    return [
        _change(
            ChangeKind.ENTITY_METADATA_CHANGED,
            entity,
            f"{entity} {name} changed",
            getattr(old, name),
            getattr(new, name),
            attribute=name,
        )
        for name in ENTITY_METADATA_ATTRIBUTES
        if getattr(old, name) != getattr(new, name)
    ]


def _identifier_changes(
    entity: str, old: EntityDefSpec, new: EntityDefSpec
) -> list[SpecChange]:
    """Classify what the entity is keyed by, rather than where the marker sits.

    Two questions, in order. Did the *effective* identifier move — the field
    :func:`~metaseed.specs.schema.identifying_field` resolves to, whether it was
    declared or inferred? That re-keys existing data, so it is breaking, and it
    happens whether the cause is a marker or a reordering that puts a different
    field first. Failing that, did a marker appear or disappear over the field
    inference already chose? Then the format now says out loud what it was
    already doing, which no dataset can tell apart (#212).
    """
    before = identifying_field(old.fields)
    after = identifying_field(new.fields)
    before_name = before.name if before else None
    after_name = after.name if after else None

    if before_name != after_name:
        return [
            _change(
                ChangeKind.IDENTIFIER_CHANGED,
                entity,
                f"{entity} is identified by {after_name!r} instead of {before_name!r}",
                before_name,
                after_name,
            )
        ]

    declared_before = bool(before and before.is_identifier)
    declared_after = bool(after and after.is_identifier)
    if declared_before != declared_after:
        verb = "declares" if declared_after else "no longer declares"
        return [
            _change(
                ChangeKind.IDENTIFIER_DECLARED,
                entity,
                f"{entity} {verb} {after_name!r} as its identifier, which is "
                f"the field it was already keyed by",
                declared_before,
                declared_after,
            )
        ]
    return []


def _entity_changes(old: ProfileSpec, new: ProfileSpec) -> list[SpecChange]:
    """Classify entities removed, added, and edited."""
    found: list[SpecChange] = []
    found.extend(
        _change(
            ChangeKind.ENTITY_REMOVED,
            name,
            f"entity {name} was removed",
            old.entities[name],
        )
        for name in (n for n in old.entities if n not in new.entities)
    )
    found.extend(
        _change(
            ChangeKind.ENTITY_ADDED,
            name,
            f"entity {name} was added",
            None,
            new.entities[name],
        )
        for name in (n for n in new.entities if n not in old.entities)
    )
    for name in (n for n in new.entities if n in old.entities):
        before, after = old.entities[name], new.entities[name]
        found.extend(_entity_metadata_changes(name, before, after))
        found.extend(_identifier_changes(name, before, after))
        found.extend(_field_set_changes(name, before, after))
    return found


def _rule_changes(old: ProfileSpec, new: ProfileSpec) -> list[SpecChange]:
    """Classify validation rules removed, added, and edited.

    An added or edited rule is breaking: a rule exists to reject data, so a new
    one can reject data the previous version accepted.
    """
    old_rules: dict[str, ValidationRuleSpec] = {r.name: r for r in old.validation_rules}
    new_rules: dict[str, ValidationRuleSpec] = {r.name: r for r in new.validation_rules}
    found: list[SpecChange] = []

    found.extend(
        _change(
            ChangeKind.VALIDATION_RULE_REMOVED,
            name,
            f"validation rule {name!r} was removed",
            old_rules[name],
        )
        for name in (n for n in old_rules if n not in new_rules)
    )
    found.extend(
        _change(
            ChangeKind.VALIDATION_RULE_ADDED,
            name,
            f"validation rule {name!r} was added",
            None,
            new_rules[name],
        )
        for name in (n for n in new_rules if n not in old_rules)
    )
    for name in (n for n in new_rules if n in old_rules):
        before, after = old_rules[name], new_rules[name]
        if before == after:
            continue
        predicate_only = _predicate_change(name, before, after)
        found.append(
            predicate_only
            or _change(
                ChangeKind.VALIDATION_RULE_CHANGED,
                name,
                f"validation rule {name!r} changed",
                before,
                after,
            )
        )
    return found


def _predicate_change(
    name: str, old: ValidationRuleSpec, new: ValidationRuleSpec
) -> SpecChange | None:
    """Classify a rule edit whose only difference is its predicate.

    A rule with a predicate fails a record when the predicate selects it *and*
    the rule body fails, so narrowing the selection can only reject less --
    except on a lower bound, where narrowing the counted population is exactly
    how a record that satisfied ``min_items`` stops satisfying it.

    Which of two predicates selects a superset of the other is predicate
    containment, undecidable here in general, so every predicate-to-predicate
    edit reports breaking. That is the same policy the module already applies to
    a changed regular expression, and for the same reason.

    Args:
        name: The rule name, used as the change target.
        old: The rule as it was.
        new: The rule as it is.

    Returns:
        The classified change, or ``None`` when the rules differ in more than
        their predicate (the caller then reports the coarser kind).
    """
    if old.where == new.where:
        return None
    if old.model_copy(update={"where": None}) != new.model_copy(update={"where": None}):
        return None

    if old.where is None and new.where is not None:
        narrows_a_lower_bound = new.min_items is not None
        kind = (
            ChangeKind.RULE_PREDICATE_NARROWED_COUNT
            if narrows_a_lower_bound
            else ChangeKind.RULE_PREDICATE_ADDED
        )
        detail = (
            " -- it counts fewer items, so a record that met 'min_items' may no longer"
            if narrows_a_lower_bound
            else ""
        )
        message = (
            f"validation rule {name!r} now applies only where "
            f"{render_predicate(new.where)}{detail}"
        )
    elif new.where is None and old.where is not None:
        kind = ChangeKind.RULE_PREDICATE_REMOVED
        message = (
            f"validation rule {name!r} no longer restricts itself to "
            f"{render_predicate(old.where)}, so it applies to everything"
        )
    elif old.where is not None and new.where is not None:
        kind = ChangeKind.RULE_PREDICATE_CHANGED
        message = (
            f"validation rule {name!r} applies where "
            f"{render_predicate(new.where)} instead of {render_predicate(old.where)}"
        )
    else:  # pragma: no cover - both None means they were equal above
        return None
    return _change(kind, name, message, old.where, new.where)


def _profile_changes(old: ProfileSpec, new: ProfileSpec) -> list[SpecChange]:
    """Classify profile-level differences.

    ``version`` and ``spec_version`` are excluded on purpose: the comparator
    describes the content, and the version is the claim being checked against it.
    """
    target = new.name or old.name or "profile"
    found: list[SpecChange] = []
    if old.root_entity != new.root_entity:
        found.append(
            _change(
                ChangeKind.ROOT_ENTITY_CHANGED,
                target,
                f"root entity changed from {old.root_entity} to {new.root_entity}",
                old.root_entity,
                new.root_entity,
            )
        )
    found.extend(
        _change(
            ChangeKind.PROFILE_METADATA_CHANGED,
            target,
            f"profile {name} changed",
            getattr(old, name),
            getattr(new, name),
            attribute=name,
        )
        for name in PROFILE_METADATA_ATTRIBUTES
        if getattr(old, name) != getattr(new, name)
    )
    return found


def compare_specs(old: ProfileSpec, new: ProfileSpec) -> SpecComparison:
    """Classify every difference between two versions of a profile spec.

    Args:
        old: The spec being superseded.
        new: The spec superseding it.

    Returns:
        A :class:`SpecComparison` holding the classified changes, the two
        partitions, and the version bump they require.
    """
    changes = [
        *_profile_changes(old, new),
        *_entity_changes(old, new),
        *_rule_changes(old, new),
    ]
    return SpecComparison(
        old_version=old.version, new_version=new.version, changes=tuple(changes)
    )


def required_bump(old: ProfileSpec, new: ProfileSpec) -> BumpLevel:
    """Return the smallest honest version bump from ``old`` to ``new``.

    Args:
        old: The spec being superseded.
        new: The spec superseding it.

    Returns:
        ``"major"`` if any change is breaking, ``"patch"`` if every change is
        editorial, ``"minor"`` for any other set of compatible changes, and
        ``"none"`` if the content is identical.
    """
    return compare_specs(old, new).required_bump
