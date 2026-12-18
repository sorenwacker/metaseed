"""Validation engine for running multiple rules.

This module provides the validation engine that coordinates rule execution.
"""

import contextlib
import logging
import re
from typing import Any, Self

from metaseed.specs.loader import PATTERN_MERGED_TYPES, SpecLoader, SpecLoadError
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    FieldType,
    ProfileSpec,
    ValidationRuleSpec,
    applies_to_entity,
    comparable_entity_name,
    identifying_field,
)
from metaseed.validators.base import ValidationCheck, ValidationError, ValidationRule
from metaseed.validators.rules import (
    ConditionalRequirementRule,
    ConditionalRule,
    CoordinatePairRule,
    DateRangeRule,
    ListCardinalityRule,
    NumericRangeRule,
    PatternRule,
    RequiredFieldsRule,
    UniqueIdPatternRule,
)

logger = logging.getLogger(__name__)

# Field types whose rule-level ``pattern`` the model factory cannot enforce via a
# Pydantic pattern (uri -> AnyUrl; ontology_term). For these the engine adds a
# PatternRule; string patterns are already merged onto the field (see
# ``loader._merge_rule_constraints_into_fields``).
_ENGINE_PATTERN_TYPES = frozenset({FieldType.URI, FieldType.ONTOLOGY_TERM})

# Field types a `>=`/`<=` condition compares as quantities rather than dates.
_NUMERIC_RANGE_TYPES = frozenset({FieldType.INTEGER, FieldType.FLOAT})


class ValidationEngine:
    """Engine for running validation rules.

    Collects and runs validation rules against data, aggregating all
    errors from all rules.
    """

    def __init__(self: Self) -> None:
        """Initialize the engine with an empty rule list."""
        self.rules: list[ValidationRule] = []

    def add_rule(self: Self, rule: ValidationRule) -> Self:
        """Add a validation rule to the engine.

        Args:
            rule: Validation rule to add.

        Returns:
            Self for chaining.
        """
        self.rules.append(rule)
        return self

    def validate(self: Self, data: dict[str, Any]) -> list[ValidationError]:
        """Run all rules against the data.

        Args:
            data: Dictionary to validate.

        Returns:
            List of all validation errors from all rules.
        """
        errors: list[ValidationError] = []
        for rule in self.rules:
            errors.extend(rule.validate(data))
        return errors

    def validate_with_report(self: Self, data: dict[str, Any]) -> list[ValidationCheck]:
        """Run all rules and return detailed check results.

        Unlike validate(), this returns both passed and failed checks,
        allowing for comprehensive reporting.

        Args:
            data: Dictionary to validate.

        Returns:
            List of ValidationCheck instances for all checks performed.
        """
        checks: list[ValidationCheck] = []
        for rule in self.rules:
            errors = rule.validate(data)
            rule_name = rule.name

            if errors:
                checks.extend(
                    ValidationCheck(
                        field=error.field,
                        check=rule_name,
                        passed=False,
                        message=error.message,
                    )
                    for error in errors
                )
            else:
                # Rule passed - determine which field(s) were checked
                fields = self._get_rule_fields(rule)
                checks.extend(
                    ValidationCheck(
                        field=field,
                        check=rule_name,
                        passed=True,
                        message=None,
                    )
                    for field in fields
                )
        return checks

    def _get_rule_fields(self: Self, rule: ValidationRule) -> list[str]:
        """Get field names that a rule applies to.

        Args:
            rule: The validation rule.

        Returns:
            List of field names the rule validates.
        """
        # Check for common field attributes on rules
        if hasattr(rule, "fields"):
            # RequiredFieldsRule has fields attribute
            return list(rule.fields)
        if hasattr(rule, "field"):
            # Single-field rules like UniqueIdPatternRule
            return [rule.field]
        if hasattr(rule, "start_field") and hasattr(rule, "end_field"):
            # DateRangeRule
            return [rule.start_field, rule.end_field]
        if hasattr(rule, "lat_field") and hasattr(rule, "lon_field"):
            # CoordinatePairRule
            return [rule.lat_field, rule.lon_field]
        if hasattr(rule, "_fields"):
            # ConditionalRule extracts fields from condition
            return list(rule._fields)
        return []


# The explicit `type:` values a validation rule may declare. Kept in sync with
# the documented list in ValidationRuleSpec and _create_rule_by_type's branches.
# A rule that sets `type:` to anything outside this set is a spec error (e.g. a
# typo like "unique" for "uniqueness") and is rejected loudly rather than being
# silently dropped, which would let the rule never run and invalid data pass.
_VALID_RULE_TYPES = frozenset(
    {
        "conditional",
        "date_range",
        "coordinate_pair",
        "cardinality",
        "uniqueness",
        "reference",
    }
)


def _create_rule_by_type(
    rule_spec: ValidationRuleSpec,
    field_types: dict[str, FieldType] | None = None,
    item_label_field: str | None = None,
) -> ValidationRule | None:
    """Create a rule based on explicit type field.

    Args:
        rule_spec: The rule specification.
        field_types: Declared field types for the entity, so a comparison is
            routed by what it compares.
        item_label_field: For a predicated cardinality rule, the field naming an
            item of the counted list, so a failure can say which members it
            counted rather than only how many.

    Returns:
        A ValidationRule instance, or None for a declared type that this engine
        does not enforce (see the ``uniqueness`` and ``reference`` branches).
    """
    rule_type = rule_spec.type

    if rule_type == "conditional":
        if rule_spec.when is not None and rule_spec.require:
            return ConditionalRequirementRule(
                when=rule_spec.when,
                require=rule_spec.require,
                rule_name=rule_spec.name,
                message=rule_spec.message,
            )
        if not rule_spec.condition:
            return None
        return _condition_rule(rule_spec, rule_spec.condition, field_types)

    if rule_type == "date_range":
        # Named fields if the rule gives them, else the condition's operands.
        start_field = rule_spec.start_field
        end_field = rule_spec.end_field
        if not start_field or not end_field:
            operands = _parse_comparison(rule_spec.condition)
            if operands:
                start_field, end_field = operands
        if not start_field or not end_field:
            return None
        # Routed by what it compares, exactly as an inferred rule is: declaring
        # the type must not be a way back to the bug the other path lost.
        return _range_rule(
            start_field,
            end_field,
            rule_spec.message,
            field_types,
            declared_type="date_range",
            rule_name=rule_spec.name,
        )

    if rule_type == "coordinate_pair":
        lat_field = rule_spec.lat_field or "latitude"
        lon_field = rule_spec.lon_field or "longitude"
        return CoordinatePairRule(
            lat_field=lat_field,
            lon_field=lon_field,
            rule_name=rule_spec.name,
            message=rule_spec.message,
        )

    if rule_type == "cardinality":
        if not rule_spec.field:
            return None
        return ListCardinalityRule(
            field=rule_spec.field,
            min_items=rule_spec.min_items,
            max_items=rule_spec.max_items,
            rule_name=rule_spec.name,
            message=rule_spec.message,
            where=rule_spec.where,
            label_field=item_label_field,
        )

    # A uniqueness or reference rule is a question about the records around
    # this one - siblings sharing a value, an identifier defined elsewhere -
    # and this engine only ever sees one record. Both are enforced over the
    # whole tree by DatasetValidator (_validate_uniqueness, _validate_
    # references), which reads the rule spec directly. Building an engine rule
    # here would produce one that can never fire.
    return None


def _parse_comparison(condition: str | None) -> tuple[str, str] | None:
    """The two operands of a ``>=``/``<=`` condition, lower bound first.

    ``end_date >= start_date`` reads "end is at or after start", so the operand
    on the right is the lower bound. Written once: this parsing existed twice,
    and the copies drifted the moment one of them learned to route by type.
    """
    if not condition:
        return None
    if ">=" not in condition and "<=" not in condition:
        return None
    match condition.replace(">=", " ").replace("<=", " ").split():
        case [left, right]:
            return (right, left) if ">=" in condition else (left, right)
        case _:
            return None


def _range_rule(
    lower: str,
    upper: str,
    message: str | None,
    field_types: dict[str, FieldType] | None,
    *,
    declared_type: str | None = None,
    rule_name: str = "",
) -> ValidationRule:
    """A range rule of the kind its operands call for.

    Args:
        lower: Field holding the lower bound.
        upper: Field holding the upper bound.
        message: The rule's own message, if it has one.
        field_types: Declared types for the entity, or ``None`` when the caller
            does not know them — in which case the dates reading stands, as it
            did for every rule before this.
        declared_type: What the rule said it was, when it said anything. Used
            only to report a contradiction.
        rule_name: For that report.

    Returns:
        A :class:`NumericRangeRule` when both operands are declared numbers,
        otherwise a :class:`DateRangeRule`.
    """
    if not _compares_numbers(lower, upper, field_types):
        return DateRangeRule(
            start_field=lower,
            end_field=upper,
            message=message,
            rule_name=rule_name or "date_range",
        )

    if declared_type == "date_range":
        # The data decides: a float field cannot hold a date, so the rule as
        # declared could never pass. Said out loud rather than quietly
        # reinterpreted, because the profile is wrong and its author should
        # learn that from something other than absent errors.
        logger.warning(
            "Validation rule '%s' declares type 'date_range' but compares "
            "numeric fields %s and %s; checking it as a numeric range.",
            rule_name,
            lower,
            upper,
        )
    return NumericRangeRule(
        lower_field=lower,
        upper_field=upper,
        message=message,
        rule_name=rule_name or "numeric_range",
    )


def _compares_numbers(
    lower: str, upper: str, field_types: dict[str, FieldType] | None
) -> bool:
    """Whether both operands are declared as numbers.

    Both, not either: a comparison between a number and something else is not a
    numeric range, and guessing at it would be worse than the date reading it
    replaces. Unknown types keep the date reading, which is what every rule
    predating this got.
    """
    if not field_types:
        return False
    return all(field_types.get(name) in _NUMERIC_RANGE_TYPES for name in (lower, upper))


def _infer_rule_type(
    rule_spec: ValidationRuleSpec,
    field_types: dict[str, FieldType] | None = None,
    item_label_field: str | None = None,
) -> ValidationRule | None:
    """Infer rule type from fields (backward compatibility).

    Args:
        rule_spec: The rule specification.
        field_types: Field name -> declared type for the entity the rule is
            being built for. Used to route a comparison by what it compares;
            without it a comparison is read as a date range, which is what the
            engine did for every profile before #246.
        item_label_field: For a predicated cardinality rule, the field naming an
            item of the counted list.

    Returns:
        A ValidationRule instance, or None if type cannot be inferred or is
        enforced elsewhere.
    """
    # A value-dependent requirement is recognisable from its own keys, and is
    # checked before the rest: `when`/`require` name no field of their own, so
    # nothing below would infer it.
    if rule_spec.when is not None and rule_spec.require:
        return ConditionalRequirementRule(
            when=rule_spec.when,
            require=rule_spec.require,
            rule_name=rule_spec.name,
            message=rule_spec.message,
        )

    # Skip rules handled by Pydantic constraints (these are documented in the spec
    # but shouldn't create engine rules)
    if rule_spec.pattern and rule_spec.field:
        return None  # Handled by Pydantic pattern constraint

    if (
        rule_spec.minimum is not None or rule_spec.maximum is not None
    ) and rule_spec.field:
        return None  # Handled by Pydantic ge/le constraints

    if rule_spec.enum and rule_spec.field:
        return None  # Handled by Pydantic Literal types

    # Cardinality rules
    if (
        rule_spec.min_items is not None or rule_spec.max_items is not None
    ) and rule_spec.field:
        return ListCardinalityRule(
            field=rule_spec.field,
            min_items=rule_spec.min_items,
            max_items=rule_spec.max_items,
            rule_name=rule_spec.name,
            message=rule_spec.message,
            where=rule_spec.where,
            label_field=item_label_field,
        )

    # Uniqueness and reference rules span records, so they are enforced by
    # DatasetValidator over the whole tree, not here (see _create_rule_by_type).
    if (rule_spec.unique_within or rule_spec.reference) and rule_spec.field:
        return None

    # Conditional rules
    if rule_spec.condition:
        # Handle special cases first
        if "latitude" in rule_spec.condition and "longitude" in rule_spec.condition:
            # Coordinate pair rule: read the actual field names out of the
            # condition rather than assuming a fixed prefix. This makes the rule
            # target the real fields for any entity (material_source_latitude,
            # biological_material_latitude, a bare latitude, ...) instead of
            # silently validating nonexistent lat/lon fields.
            tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", rule_spec.condition)
            lat_field = next((t for t in tokens if t.endswith("latitude")), "latitude")
            lon_field = next(
                (t for t in tokens if t.endswith("longitude")), "longitude"
            )
            return CoordinatePairRule(
                lat_field=lat_field,
                lon_field=lon_field,
                rule_name=rule_spec.name,
                message=rule_spec.message,
            )

        return _condition_rule(rule_spec, rule_spec.condition, field_types)

    return None


def _condition_rule(
    rule_spec: ValidationRuleSpec,
    condition: str,
    field_types: dict[str, FieldType] | None,
) -> ValidationRule:
    """The rule a ``condition`` describes, whatever the rule's declared type.

    A comparison (``end_date >= start_date``) is a range check, routed by what
    it compares: Darwin Core declares ``maximumDepthInMeters >=
    minimumDepthInMeters``, which read as a date range reported two floats as
    "not a valid date" (#246). Anything else is presence logic. Written once:
    a ``type: conditional`` rule once handed a comparison to the presence
    reading, which took ``>=`` for a field and failed every record (#781).

    Args:
        rule_spec: The rule, for its name and message.
        condition: Its condition.
        field_types: Declared types for the entity, or ``None``.

    Returns:
        A range rule for a comparison, otherwise a :class:`ConditionalRule`.
    """
    operands = _parse_comparison(condition)
    if operands:
        return _range_rule(
            *operands, rule_spec.message, field_types, rule_name=rule_spec.name
        )
    return ConditionalRule(
        condition=condition,
        rule_name=rule_spec.name,
        message=rule_spec.message,
    )


def _create_rule_from_spec(
    rule_spec: ValidationRuleSpec,
    field_types: dict[str, FieldType] | None = None,
    item_label_field: str | None = None,
) -> ValidationRule | None:
    """Create a ValidationRule instance from a ValidationRuleSpec.

    Args:
        rule_spec: The rule specification from the YAML.
        field_types: Field name -> declared type for the entity this rule is
            for, so a comparison is routed by what it compares. Optional: a
            caller that does not know the entity gets the previous reading.
        item_label_field: For a predicated cardinality rule, the field naming an
            item of the counted list.

    Returns:
        A ValidationRule instance, or None if the rule is enforced somewhere
        other than this engine.

    Note:
        If `type` field is set, uses explicit type creation.
        Otherwise, infers type from other fields (backward compatibility).

        The following rule types are handled by Pydantic constraints
        and return None:
        - Pattern rules (Pydantic pattern constraint)
        - Numeric range rules (Pydantic ge/le constraints)
        - Enum rules (Pydantic Literal types)

        Uniqueness and reference rules also return None: they span records and
        are enforced by DatasetValidator.
    """
    # Explicit type takes precedence
    if rule_spec.type:
        if rule_spec.type not in _VALID_RULE_TYPES:
            valid = ", ".join(sorted(_VALID_RULE_TYPES))
            raise ValueError(
                f"Validation rule '{rule_spec.name}' has unknown type "
                f"'{rule_spec.type}'. Valid types are: {valid}."
            )
        return _create_rule_by_type(rule_spec, field_types, item_label_field)

    # Legacy: infer from fields (backward compatibility)
    return _infer_rule_type(rule_spec, field_types, item_label_field)


def _applies_to_entity(rule_spec: ValidationRuleSpec, entity: str) -> bool:
    """Check if a rule applies to a specific entity.

    Delegates to :func:`metaseed.specs.schema.applies_to_entity`, the one
    matcher the load-time predicate checks use too — two matchers is how a
    rule ends up checked under one reading and enforced under another.

    Args:
        rule_spec: The rule specification.
        entity: Entity name to check, in any of the spellings callers use.

    Returns:
        True if rule applies to this entity.
    """
    return applies_to_entity(rule_spec.applies_to, entity)


def _profile_rules_for_entity(
    entity: str,
    profile_spec: ProfileSpec,
) -> list[ValidationRule]:
    """Build the rules a profile declares for one entity.

    Args:
        entity: Entity name (e.g., "Investigation").
        profile_spec: The loaded profile specification.

    Returns:
        One ValidationRule per declared rule that applies to the entity and is
        not already enforced as a Pydantic constraint.
    """
    wanted = comparable_entity_name(entity)
    entity_def = next(
        (
            e
            for n, e in profile_spec.entities.items()
            if comparable_entity_name(n) == wanted
        ),
        None,
    )
    field_types = {f.name: f.type for f in entity_def.fields} if entity_def else {}

    rules: list[ValidationRule] = []
    for rule_spec in profile_spec.validation_rules:
        if not _applies_to_entity(rule_spec, entity):
            continue
        # A pattern on a uri/ontology_term field can't be a Pydantic
        # constraint, so enforce it here rather than let it silently drop.
        if (
            rule_spec.pattern
            and rule_spec.field
            and field_types.get(rule_spec.field) in _ENGINE_PATTERN_TYPES
        ):
            rules.append(
                PatternRule(
                    field=rule_spec.field,
                    pattern=rule_spec.pattern,
                    message=rule_spec.message or rule_spec.description or None,
                )
            )
            continue
        rule = _create_rule_from_spec(
            rule_spec,
            field_types,
            _item_label_field(rule_spec, entity_def, profile_spec),
        )
        if rule:
            rules.append(rule)
    return rules


def _item_label_field(
    rule_spec: ValidationRuleSpec,
    entity_def: EntityDefSpec | None,
    profile_spec: ProfileSpec,
) -> str | None:
    """The field naming one item of the list a predicated rule counts.

    Read from the item entity's declared identity markers rather than guessed
    from field names: a field marked ``is_label`` says what to call the thing,
    and failing that the identifier does. Used only to make a message readable,
    so ``None`` is a fine answer.
    """
    if rule_spec.where is None or not rule_spec.field or entity_def is None:
        return None
    field = next((f for f in entity_def.fields if f.name == rule_spec.field), None)
    item_entity = (
        profile_spec.entities.get(field.items) if field and field.items else None
    )
    if item_entity is None:
        return None
    labelled = next((f for f in item_entity.fields if f.is_label), None)
    if labelled:
        return labelled.name
    identifier = identifying_field(item_entity.fields)
    return identifier.name if identifier else None


def _child_collection_fields(entity: str, profile_spec: ProfileSpec) -> set[str]:
    """Field names on ``entity`` that hold child entities rather than values.

    Args:
        entity: Entity name (e.g., "Investigation").
        profile_spec: The loaded profile specification.

    Returns:
        The names of list fields whose ``items`` is another entity of the
        profile. Empty if the profile does not define the entity.
    """
    # Through the one normaliser, as its sibling _profile_rules_for_entity
    # does: comparing on case alone matches the root and misses every nested
    # entity, which is the failure comparable_entity_name exists to prevent.
    wanted = comparable_entity_name(entity)
    entity_def = next(
        (
            e
            for n, e in profile_spec.entities.items()
            if comparable_entity_name(n) == wanted
        ),
        None,
    )
    if entity_def is None:
        return set()

    entity_names = {comparable_entity_name(name) for name in profile_spec.entities}
    return {
        f.name
        for f in entity_def.fields
        if f.type == FieldType.LIST
        and f.items
        and comparable_entity_name(f.items) in entity_names
    }


def create_engine_for_extracted_record(
    entity: str,
    profile_spec: ProfileSpec,
) -> ValidationEngine:
    """Create an engine for a single extracted record.

    An extracted record is one source row mapped onto an entity: it is flat,
    its child entities are extracted as records of their own, and the records
    around it are not visible. Only the profile rules that such a record can
    answer are added, because a rule that cannot see its data does not pass -
    it reports every record as bad.

    Excluded here, on top of what no engine enforces (``uniqueness`` and
    ``reference``, which span records and belong to ``DatasetValidator``):

    - ``cardinality`` over a child collection: the children are separate
      records, so the parent never holds them and the count is always zero.
    - Rules derived from the entity spec rather than declared by the profile
      (required fields, identifier patterns): ``ExtractionContext`` reports
      missing required fields itself.

    Args:
        entity: Entity name (e.g., "Investigation").
        profile_spec: The loaded profile specification the record belongs to.

    Returns:
        Configured ValidationEngine instance, empty if the profile declares no
        applicable rule for the entity.
    """
    child_collections = _child_collection_fields(entity, profile_spec)
    engine = ValidationEngine()

    for rule in _profile_rules_for_entity(entity, profile_spec):
        if isinstance(rule, ListCardinalityRule) and rule.field in child_collections:
            continue
        engine.add_rule(rule)

    return engine


def _declared_pattern(
    field_name: str, entity: str, profile_spec: ProfileSpec | None
) -> ValidationRuleSpec | None:
    """The profile's own pattern rule for a field, if it declares one."""
    if profile_spec is None:
        return None
    for rule_spec in profile_spec.validation_rules:
        if (
            rule_spec.pattern
            and rule_spec.field == field_name
            and _applies_to_entity(rule_spec, entity)
        ):
            return rule_spec
    return None


def _identifier_rule(
    field: FieldSpec, entity: str, profile_spec: ProfileSpec | None
) -> ValidationRule | None:
    """How this profile's identifier field is checked.

    The default — alphanumerics, underscores and hyphens — is MIAPPE's, and was
    applied to every field named ``identifier`` or ``unique_id`` in every
    profile, chosen by name. A DiSSCo specimen is identified by a DOI, which
    contains ``:`` and ``/``, so the profile's own pattern and the imposed one
    could not both be satisfied and no valid specimen could be created (#246).

    Where the profile or the field states what its identifier looks like, that
    statement is enforced instead. Where nothing is stated, the default stands:
    an identifier with a space in it breaks every reference that names it.

    Returns:
        The rule to add, or ``None`` when the declared pattern is already
        enforced elsewhere and adding it here would report it twice.
    """
    declared = _declared_pattern(field.name, entity, profile_spec)
    if declared is not None:
        if field.type in _ENGINE_PATTERN_TYPES or field.type in PATTERN_MERGED_TYPES:
            # Added by _profile_rules_for_entity, or merged onto the field and
            # checked by the model: a second rule reported it twice (#835).
            return None
        return PatternRule(
            field=field.name,
            pattern=declared.pattern or "",
            message=declared.message or declared.description or None,
        )

    own = getattr(field.constraints, "pattern", None) if field.constraints else None
    if own:
        # The model checks a field's own pattern on every type but ``uri``,
        # whose pattern the engine checks (_uri_pattern_rules skips this field).
        if field.type != FieldType.URI:
            return None
        return PatternRule(field=field.name, pattern=own)

    return UniqueIdPatternRule(field=field.name)


def _uri_pattern_rules(entity_spec: Any, skip: str | None) -> list[ValidationRule]:
    """Rules for the field-level ``pattern`` constraints on ``uri`` fields.

    The model factory leaves these off the Pydantic field, since a regex cannot
    be applied to ``AnyUrl`` (#312), so the engine checks the value as written.

    Args:
        entity_spec: The entity's :class:`EntitySpec`.
        skip: The identifier field, whose own pattern ``_identifier_rule``
            already enforces.

    Returns:
        One :class:`PatternRule` per ``uri`` field declaring a pattern.
    """
    return [
        PatternRule(field=field.name, pattern=field.constraints.pattern)
        for field in entity_spec.fields
        if field.type == FieldType.URI
        and field.constraints is not None
        and field.constraints.pattern
        and field.name != skip
    ]


def create_engine_for_entity(
    entity: str,
    version: str = "1.2",
    profile: str = "miappe",
) -> ValidationEngine:
    """Create a validation engine configured for a specific entity.

    Loads the entity spec and profile validation rules, configuring
    appropriate validation rules based on both.

    Args:
        entity: Entity name (e.g., "Investigation").
        version: Profile version (e.g., "1.1").
        profile: Profile name (e.g., "miappe", "combined").

    Returns:
        Configured ValidationEngine instance.
    """
    loader = SpecLoader()
    profile_spec = None
    # A missing profile is not fatal here: the entity spec below may still
    # describe the entity, and build_engine_for_entity reports the case where
    # neither does.
    with contextlib.suppress(SpecLoadError):
        profile_spec = loader.load_profile(version, profile)
    try:
        entity_spec = loader.load_entity(entity, version, profile)
    except SpecLoadError:
        entity_spec = None

    return build_engine_for_entity(
        entity, entity_spec, profile_spec, origin=f"{profile} v{version}"
    )


def build_engine_for_entity(
    entity: str,
    entity_spec: Any,
    profile_spec: Any,
    origin: str = "the supplied spec",
) -> ValidationEngine:
    """Configure an engine from specs the caller already holds.

    Separated from :func:`create_engine_for_entity` so a client composed with a
    spec — ``MetaseedClient.from_spec`` / ``from_yaml`` — validates against that
    spec instead of one re-resolved by name, which for a supplied spec does not
    exist on disk at all.

    Args:
        entity: Entity name.
        entity_spec: Its :class:`EntitySpec`, or ``None`` if the profile does
            not describe it separately.
        profile_spec: The :class:`ProfileSpec` carrying the validation rules,
            or ``None``.
        origin: What to name in the error when the entity is in neither, so a
            missing profile and a missing entity read differently.

    Returns:
        A configured :class:`ValidationEngine`.

    Raises:
        SpecLoadError: The entity appears in neither spec.
    """
    engine = ValidationEngine()
    entity_found = False

    if profile_spec is not None and entity.lower() in [
        e.lower() for e in profile_spec.entities
    ]:
        entity_found = True

    if entity_spec is not None:
        entity_found = True

        required_fields = [f.name for f in entity_spec.get_required_fields()]
        if required_fields:
            engine.add_rule(RequiredFieldsRule(fields=required_fields))

        identifier_field = None
        for field in entity_spec.fields:
            if field.name in ("unique_id", "identifier"):
                identifier_field = field.name
                rule = _identifier_rule(field, entity, profile_spec)
                if rule is not None:
                    engine.add_rule(rule)
                break

        for rule in _uri_pattern_rules(entity_spec, skip=identifier_field):
            engine.add_rule(rule)

    if profile_spec is not None:
        for rule in _profile_rules_for_entity(entity, profile_spec):
            engine.add_rule(rule)

    if not entity_found:
        raise SpecLoadError(f"Entity not found: {entity} ({origin})")

    return engine
