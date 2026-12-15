"""What :meth:`SpecBuilder.validate` and :meth:`SpecBuilder.warnings` find in a draft.

The checks read a :class:`ProfileSpec` and change nothing, so they live apart
from the editing operations in :mod:`metaseed.specs.builder`. ``field_issues``
reports defects; the two ``*_warnings`` report advisories (see
``docs/architecture/spec-builder.md``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from metaseed.specs.schema import FieldSpec, FieldType, identifying_field

if TYPE_CHECKING:
    from metaseed.specs.schema import ProfileSpec

_IDENTIFIER_NAME_HINTS: tuple[str, ...] = (
    "id",
    "identifier",
    "uuid",
    "accession",
    "doi",
    "code",
)
"""Field-name words that state the field is an identifier.

Used only to keep the weak-identifier advisory quiet, never to resolve identity:
resolution reads ``is_identifier``. A field the author named ``sample_id`` is
taken at its word even though it is optional; a field named ``name`` or ``title``
is not, because those state a display *label*, which is precisely what the
markers exist to keep separate from identity.
"""


def _name_states_an_identifier(name: str) -> bool:
    """Whether a field's own name claims it identifies the entity."""
    lowered = name.lower()
    if lowered in _IDENTIFIER_NAME_HINTS:
        return True
    if any(lowered.endswith(f"_{hint}") for hint in _IDENTIFIER_NAME_HINTS):
        return True
    # camelCase identifiers such as Darwin Core's `locationID`.
    return name.endswith("ID") and name != "ID"


def missing_example_warnings(spec: ProfileSpec) -> list[str]:
    """Report an entity whose value fields carry no ``example``.

    Every field that holds a value carries an example (``docs/api/
    schema-specs.md``, Fields): the hub's field panel and a generated
    template show nothing for a field without one. A list or entity field
    whose items name another entity holds child records, which the example
    dataset illustrates, so it is not asked for one. One warning per
    entity, naming the fields, so a long draft reads as a short list.

    Args:
        spec: The draft.

    Returns:
        One advisory per entity with fields that lack an example.
    """
    issues: list[str] = []
    for entity_name, entity_def in spec.entities.items():
        missing = [
            f.name
            for f in entity_def.fields
            if f.example is None and not _holds_child_records(spec, f)
        ]
        if missing:
            issues.append(
                f"{entity_name}: no example on {', '.join(missing)}. "
                "Every field that holds a value carries an example."
            )
    return issues


def _holds_child_records(spec: ProfileSpec, field: FieldSpec) -> bool:
    """Whether the field nests another entity rather than holding a value."""
    return (
        field.type in (FieldType.LIST, FieldType.ENTITY)
        and field.items in spec.entities
    )


def weak_identifier_warnings(spec: ProfileSpec) -> list[str]:
    """Report an entity whose identifier is inferred onto a weak field.

    Which field is asked about comes from
    :func:`~metaseed.specs.schema.identifying_field`, the one definition of
    the rule, so the advisory cannot name a different field than the one a
    dataset actually gets indexed by.

    A field is "weak" when nothing in the spec says its value will be present
    (not ``required``), distinguishing (no ``unique_within``) or shaped (no
    ``pattern``, ``enum`` or ``options``), it is free text (``string``), and
    its own name does not state that it is an identifier.

    Args:
        spec: The draft.

    Returns:
        One advisory per entity identified by a weak inferred field.
    """
    issues: list[str] = []
    for entity_name, entity_def in spec.entities.items():
        inferred = identifying_field(entity_def.fields)
        if inferred is None or inferred.is_identifier:
            continue
        if not _is_weak_identifier(inferred):
            continue
        issues.append(
            f"{entity_name}: no field declares is_identifier, so the "
            f"identifier is inferred as '{inferred.name}', an optional "
            f"free-text field. Mark the intended field with "
            f"is_identifier: true."
        )
    return issues


def _is_weak_identifier(field: FieldSpec) -> bool:
    """Whether a field is too unconstrained to be a credible identifier."""
    if field.required or field.type != FieldType.STRING:
        return False
    if field.allowed_values() or field.unique_within:
        return False
    if field.constraints and field.constraints.pattern:
        return False
    return not _name_states_an_identifier(field.name)


def field_issues(spec: ProfileSpec) -> list[str]:
    """Report container fields with no element type, and dangling targets.

    Also a ``reference_scope`` on a field that declares no ``reference``,
    which says how something resolves that does not exist.

    A ``list`` or ``entity`` field must name its element type in ``items``.
    The model build cannot catch an omission -- ``list`` becomes
    ``list[Any]`` and ``entity`` becomes ``Any`` whatever ``items`` says --
    so such a field validates while accepting anything and is never
    resolved as a nested entity. For a ``list``, ``items`` may name a
    primitive (``string``, ``integer``, ...); anything else must name a
    defined entity.

    Args:
        spec: The draft.

    Returns:
        One human-readable issue per offending field.
    """
    issues: list[str] = []
    defined = set(spec.entities)
    for entity_name, entity_def in spec.entities.items():
        for field in entity_def.fields:
            if (
                field.type in (FieldType.LIST, FieldType.ENTITY)
                and not (field.items or "").strip()
            ):
                issues.append(
                    f"{entity_name}.{field.name}: {field.type.value} field "
                    f"has no 'items' element type"
                )
            elif field.is_nested() and field.items and field.items not in defined:
                issues.append(
                    f"{entity_name}.{field.name}: items target "
                    f"'{field.items}' is not a defined entity"
                )
            for attr in ("reference", "parent_ref"):
                ref = getattr(field, attr)
                if ref and ref.split(".")[0] not in defined:
                    issues.append(
                        f"{entity_name}.{field.name}: {attr} target "
                        f"'{ref.split('.')[0]}' is not a defined entity"
                    )
            if field.reference_scope and not field.reference:
                # Otherwise the marker is decorative: it says how a
                # reference resolves on a field that declares none.
                issues.append(
                    f"{entity_name}.{field.name}: reference_scope "
                    f"'{field.reference_scope}' needs a 'reference'"
                )
    return issues
