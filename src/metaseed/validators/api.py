"""Validation entry-point functions.

The public ``validate`` / ``validate_entity`` / ``validate_entity_with_report``
helpers, re-exported from :mod:`metaseed.validators`.
"""

import logging
from typing import Any, Self

from pydantic import BaseModel

from metaseed.utils import to_snake_case
from metaseed.validators.base import Kind, ValidationCheck, ValidationError, has_value
from metaseed.validators.engine import create_engine_for_entity

logger = logging.getLogger(__name__)


def _pydantic_message(error: Any, entity_type: str) -> str:
    """The message for one Pydantic error, naming what a bare message leaves out.

    Pydantic reports a key the model does not declare as "Extra inputs are not
    permitted". That key is a field ``entity_type`` does not have in this
    profile version, usually one a later version renamed or removed, and the
    engine keeps its value (docs/api/client.md).
    """
    if error["type"] == "extra_forbidden":
        return (
            f"{error['loc'][0]} is not a field of {entity_type} in this profile "
            "version; move the value to a field or remove it"
        )
    return str(error["msg"])


def _pydantic_constraint_errors(
    data: dict[str, Any],
    entity_spec: Any,
    entity_type: str,
    model_class: type | None = None,
) -> list[ValidationError]:
    """Return Pydantic constraint errors for an entity's simple fields.

    Builds the spec's Pydantic model from the entity's non-nested fields and
    collects type/pattern/range/length/enum violations. Missing-required errors
    are skipped here — the engine's RequiredFieldsRule reports those, so this
    avoids duplicates. Shared by every public validation path so they enforce
    the same constraints.

    Args:
        data: Entity data dictionary.
        entity_spec: The loaded entity spec.
        entity_type: The entity type's name, for the messages.
        model_class: The spec's model, when the caller already built it; a
            caller validating many records of one type builds it once.

    Returns:
        List of constraint validation errors (empty if none).
    """
    from pydantic import ValidationError as PydanticValidationError

    from metaseed.models.factory import create_model_from_spec

    errors: list[ValidationError] = []
    try:
        model_class = model_class or create_model_from_spec(entity_spec)
        # A list of plain values (``items: string``) is the record's own field
        # and its constraints are checked here; only a field holding entities
        # is left to the tree (#712).
        nested_field_names = {f.name for f in entity_spec.fields if f.is_nested()}
        simple_data = {
            key: value
            for key, value in data.items()
            if key not in nested_field_names and not key.startswith("_")
        }
        model_class(**simple_data)
    except PydanticValidationError as e:
        lists = {f.name: f for f in entity_spec.fields if f.type.value == "list"}
        for err in e.errors():
            if err["type"] == "missing":
                continue
            kind = Kind.VALUE
            listed = lists.get(str(err["loc"][0])) if err["loc"] else None
            if listed is not None and err["type"] == "too_short":
                # Fewer entries than the list needs is a list not finished,
                # as the engine says of a list of records (#246); an empty
                # required one is the required-field rule's to report (#712).
                if listed.required and not data.get(listed.name):
                    continue
                kind = Kind.COMPLETENESS
            field_path = ".".join(str(loc) for loc in err["loc"])
            errors.append(
                ValidationError(
                    field=field_path,
                    message=_pydantic_message(err, entity_type),
                    rule="constraint",
                    kind=kind,
                )
            )
    return errors


def _unknown_entity_error(entity: str, exc: Exception) -> ValidationError:
    """The error both validate() paths return for an entity the profile lacks."""
    return ValidationError(
        field=entity, message=f"Unknown entity type: {entity} - {exc}", rule="error"
    )


def _validate_nested(
    data: dict[str, Any],
    entity: str,
    version: str,
    profile: str = "miappe",
    path: str = "",
) -> list[ValidationError]:
    """Recursively validate data and nested entities.

    Args:
        data: Dictionary to validate.
        entity: Entity type name.
        version: Profile version.
        profile: Profile name.
        path: Current path for error reporting.

    Returns:
        List of all validation errors including nested ones.
    """
    from metaseed.specs.loader import SpecLoader, SpecLoadError

    errors: list[ValidationError] = []

    # Validate current entity. An unknown entity is a returned error, exactly
    # as validate_entity() reports it: both entry points declare a list of
    # errors, and which answer a caller got used to depend on the door.

    try:
        engine = create_engine_for_entity(entity, version, profile=profile)
    except SpecLoadError as e:
        return [_unknown_entity_error(entity, e)]
    for error in engine.validate(data):
        # Prefix field with path for nested errors. `kind` rides along: a
        # rebuild that drops it silently upgrades every completeness report to
        # a blocking value error downstream.
        error_field = f"{path}.{error.field}" if path else error.field
        errors.append(
            ValidationError(
                field=error_field,
                message=error.message,
                rule=error.rule,
                kind=error.kind,
            )
        )

    # Find and validate nested list fields
    loader = SpecLoader(profile=profile)
    try:
        spec = loader.load_entity(entity, version)
    except (FileNotFoundError, KeyError, ValueError, SpecLoadError) as e:
        # Entity spec not found - return errors collected so far
        logger.debug("Could not load entity spec %s: %s", entity, e)
        return errors

    # Pydantic constraint validation (types/patterns/ranges/enums) for this entity.
    for error in _pydantic_constraint_errors(data, spec, entity):
        error_field = f"{path}.{error.field}" if path else error.field
        errors.append(
            ValidationError(
                field=error_field,
                message=error.message,
                rule=error.rule,
                kind=error.kind,
            )
        )

    for field in spec.fields:
        if field.type.value not in ("list", "entity") or not field.items:
            continue
        value = data.get(field.name)
        # An entity-typed field holds ONE child dict — Darwin Core nests its
        # Event and Organism this way — and skipping that branch left singly
        # nested children unvalidated. An empty dict is still a claimed child
        # (its required fields must be reported); an absent field is not.
        single = field.type.value == "entity"
        items = ([value] if isinstance(value, dict) else []) if single else value or []

        if not items:
            continue

        # Check if items is a known entity type
        item_entity = to_snake_case(field.items)
        try:
            loader.load_entity(item_entity, version)
        except (FileNotFoundError, KeyError, ValueError, SpecLoadError):
            # Not a known entity type, skip nested validation
            continue

        for i, item in enumerate(items):
            if isinstance(item, dict):
                label = field.name if single else f"{field.name}[{i}]"
                item_path = f"{path}.{label}" if path else label
                errors.extend(
                    _validate_nested(item, item_entity, version, profile, item_path)
                )

    return errors


def validate(
    data: dict[str, Any] | BaseModel,
    entity: str | None = None,
    version: str = "1.2",
    profile: str = "miappe",
    cascade: bool = True,
) -> list[ValidationError]:
    """Validate data against entity rules.

    Supports both dict and Pydantic model instances. When cascade=True,
    recursively validates nested entities.

    Args:
        data: Dictionary or Pydantic model to validate.
        entity: Entity name (e.g., "investigation"). Auto-detected from
            model class name if data is a BaseModel and entity is None.
        version: Profile version.
        profile: Profile name (e.g., "miappe", "isa").
        cascade: If True, recursively validate nested entities.

    Returns:
        List of validation errors. Empty if validation passes.

    Example:
        >>> # Validate a dict
        >>> errors = validate({"unique_id": "INV001"}, "investigation")

        >>> # Validate a model instance (entity auto-detected)
        >>> inv = Investigation(unique_id="INV001", title="Test")
        >>> errors = validate(inv)

        >>> # Cascade validation to nested entities
        >>> inv.studies.append(Study(unique_id="STU001", title="Study"))
        >>> errors = validate(inv, cascade=True)
    """
    # Handle Pydantic model instances
    if isinstance(data, BaseModel):
        if entity is None:
            entity = to_snake_case(data.__class__.__name__)
        data = data.model_dump(mode="json")

    if entity is None:
        raise ValueError("entity must be specified when data is a dict")

    if cascade:
        return _validate_nested(data, entity, version, profile)

    from metaseed.specs.loader import SpecLoader, SpecLoadError

    try:
        engine = create_engine_for_entity(entity, version, profile=profile)
    except SpecLoadError as e:
        return [_unknown_entity_error(entity, e)]
    errors: list[ValidationError] = list(engine.validate(data))

    try:
        spec = SpecLoader(profile=profile).load_entity(entity, version)
    except (FileNotFoundError, KeyError, ValueError, SpecLoadError):
        return errors
    errors.extend(_pydantic_constraint_errors(data, spec, entity))
    return errors


class EntityChecks:
    """The per-entity checks of one validation run, set up once per type.

    The checks every validator runs on one record: the Pydantic constraints,
    the profile's rules and, given a term source, the ontology terms. Both
    ``MetaseedClient.validate()`` and ``metaseed check`` (``DatasetValidator``)
    run them through this class, so the two cannot disagree on a record.

    Each entity type's spec, Pydantic constraint model and rule engine depend
    on the type alone, and none keeps state between records, so a run that
    validates many records builds each once. Built per run, never kept: a
    profile edited between two runs is read by the next one.
    """

    def __init__(
        self: Self,
        profile: str = "miappe",
        version: str = "1.2",
        profile_spec: Any = None,
        *,
        term_source: Any = None,
        origin: str = "the supplied spec",
    ) -> None:
        """Set up checks against a profile, by name or as a supplied spec.

        Args:
            profile: Profile name, resolved when no spec is supplied.
            version: Profile version.
            profile_spec: The profile spec carrying the validation rules, when
                the caller holds it; then nothing is resolved by name for rules.
            term_source: Where to look up the values of ``ontology_term``
                fields. ``None`` checks no terms: a lookup may need a network,
                so the caller that composes a validation run decides.
            origin: How the rules' messages name a supplied profile.
        """
        self._profile = profile
        self._version = version
        self._profile_spec = profile_spec
        self._term_source = term_source
        self._origin = origin
        self._per_type: dict[str, tuple[Any, Any, Any] | ValidationError] = {}

    def _set_up(self: Self, entity_type: str, entity_spec: Any) -> Any:
        """The (spec, model, engine) of ``entity_type``, or why it has none."""
        from metaseed.models.factory import create_model_from_spec
        from metaseed.specs.loader import SpecLoader, SpecLoadError

        if entity_spec is None:
            loader = SpecLoader(profile=self._profile)
            try:
                entity_spec = loader.load_entity(entity_type, self._version)
            except (FileNotFoundError, SpecLoadError) as e:
                return ValidationError(
                    field=entity_type,
                    message=f"Unknown entity type: {entity_type} - {e}",
                    rule="error",
                )
        if self._profile_spec is None:
            engine = create_engine_for_entity(
                entity_type, self._version, profile=self._profile
            )
        else:
            from metaseed.validators.engine import build_engine_for_entity

            engine = build_engine_for_entity(
                entity_type,
                entity_spec,
                self._profile_spec,
                origin=self._origin,
            )
        return entity_spec, create_model_from_spec(entity_spec), engine

    def findings(
        self: Self, data: dict[str, Any], entity_type: str, entity_spec: Any = None
    ) -> list[ValidationError]:
        """Validate one record of ``entity_type``.

        Args:
            data: Entity data dictionary to validate.
            entity_type: Entity type name.
            entity_spec: The entity's spec, when the caller already holds it.

        Returns:
            The record's errors, and the ontology terms no source could be
            asked about, marked ``Kind.NOT_CHECKED``: not a fault in the data,
            so a caller reports them apart from the errors. Empty if the
            record passes.
        """
        if entity_type not in self._per_type:
            self._per_type[entity_type] = self._set_up(entity_type, entity_spec)
        set_up = self._per_type[entity_type]
        if isinstance(set_up, ValidationError):
            return [set_up]
        spec, model, engine = set_up
        found = _pydantic_constraint_errors(data, spec, entity_type, model)
        found.extend(engine.validate(data))
        if self._term_source is not None:
            found.extend(self._term_findings(data, spec))
        return found

    def _term_findings(
        self: Self, data: dict[str, Any], spec: Any
    ) -> list[ValidationError]:
        """The ontology-term values of ``data`` no source knows or could ask (#215)."""
        from metaseed.services.term_check import check_entity_terms
        from metaseed.validators.term_finding import term_finding

        found = []
        for field_name, verdict in check_entity_terms(
            spec.fields, data, self._term_source
        ).items():
            finding = term_finding(
                field_name, data.get(field_name), verdict, rule="ontology_term"
            )
            if finding is not None:
                found.append(finding)
        return found


def validate_entity(
    data: dict[str, Any],
    entity_type: str,
    profile: str = "miappe",
    version: str = "1.2",
    entity_spec: Any = None,
    profile_spec: Any = None,
) -> list[ValidationError]:
    """Validate an entity with comprehensive checks.

    Combines Pydantic model validation (type checking, constraints like
    patterns, min/max length, numeric ranges) with custom validation rules
    from the profile spec (date_range, coordinate_pair, etc.).

    This is the canonical validation function that both UI and MCP should use.

    Args:
        data: Entity data dictionary to validate.
        entity_type: Entity type name (e.g., "Investigation", "Study").
        profile: Profile name (e.g., "miappe", "isa").
        version: Profile version.
        entity_spec: The entity's spec, when the caller already holds it. Given
            this, nothing is re-resolved by name — which is the only way a
            client composed with a supplied spec (``MetaseedClient.from_spec``)
            can be validated, since no file exists to re-resolve.
        profile_spec: The profile spec carrying the validation rules, on the
            same terms.

    Returns:
        List of validation errors. Empty if validation passes.

    Example:
        >>> errors = validate_entity(
        ...     {"unique_id": "INV001", "title": "Test"},
        ...     entity_type="Investigation",
        ...     profile="miappe",
        ...     version="1.2",
        ... )
    """
    return EntityChecks(profile, version, profile_spec).findings(
        data, entity_type, entity_spec
    )


def validate_entity_with_report(  # noqa: C901 - complexity 18, split in #629
    data: dict[str, Any],
    entity_type: str,
    profile: str = "miappe",
    version: str = "1.2",
) -> list[ValidationCheck]:
    """Validate an entity and return detailed check results.

    Like validate_entity(), but returns both passed and failed checks
    for comprehensive reporting. Skips checks for empty optional fields.

    Combines Pydantic model validation (type checking, constraints) with
    custom validation rules from the profile spec.

    Args:
        data: Entity data dictionary to validate.
        entity_type: Entity type name (e.g., "Investigation", "Study").
        profile: Profile name (e.g., "miappe", "isa").
        version: Profile version.

    Returns:
        List of ValidationCheck instances showing all checks performed.

    Example:
        >>> checks = validate_entity_with_report(
        ...     {"unique_id": "INV001", "title": "Test"},
        ...     entity_type="Investigation",
        ...     profile="miappe",
        ...     version="1.2",
        ... )
        >>> for check in checks:
        ...     print(f"{check.field}: {check.check} - {'PASS' if check.passed else 'FAIL'}")
    """
    from pydantic import ValidationError as PydanticValidationError

    from metaseed.models.factory import create_model_from_spec
    from metaseed.specs.loader import SpecLoader, SpecLoadError

    checks: list[ValidationCheck] = []
    loader = SpecLoader(profile=profile)

    try:
        entity_spec = loader.load_entity(entity_type, version)
    except (FileNotFoundError, SpecLoadError) as e:
        checks.append(
            ValidationCheck(
                field=entity_type,
                check="load_spec",
                passed=False,
                message=f"Unknown entity type: {entity_type} - {e}",
            )
        )
        return checks

    # Build set of required fields and optional fields with values
    required_fields = {f.name for f in entity_spec.get_required_fields()}
    optional_fields_with_values = {
        f.name for f in entity_spec.fields if not f.required and has_value(data, f.name)
    }
    fields_to_check = required_fields | optional_fields_with_values

    # Get nested field names (to exclude from Pydantic validation)
    nested_field_names = {f.name for f in entity_spec.fields if f.is_nested()}

    # 1. Pydantic validation - checks types, patterns, ranges, etc.
    try:
        model_class = create_model_from_spec(entity_spec)

        simple_data = {
            key: value
            for key, value in data.items()
            if key not in nested_field_names and not key.startswith("_")
        }

        model_class(**simple_data)

        # All Pydantic checks passed - record them
        for field in entity_spec.fields:
            if field.name in nested_field_names:
                continue
            if field.name not in fields_to_check:
                continue

            # Record type check pass
            checks.append(
                ValidationCheck(
                    field=field.name,
                    check="type",
                    passed=True,
                )
            )

            # Record constraint checks if applicable
            if field.constraints:
                if field.constraints.pattern:
                    checks.append(
                        ValidationCheck(
                            field=field.name,
                            check="pattern",
                            passed=True,
                        )
                    )
                if field.constraints.min_length is not None:
                    checks.append(
                        ValidationCheck(
                            field=field.name,
                            check="min_length",
                            passed=True,
                        )
                    )
                if field.constraints.max_length is not None:
                    checks.append(
                        ValidationCheck(
                            field=field.name,
                            check="max_length",
                            passed=True,
                        )
                    )
                if field.constraints.minimum is not None:
                    checks.append(
                        ValidationCheck(
                            field=field.name,
                            check="minimum",
                            passed=True,
                        )
                    )
                if field.constraints.maximum is not None:
                    checks.append(
                        ValidationCheck(
                            field=field.name,
                            check="maximum",
                            passed=True,
                        )
                    )
                if field.constraints.enum:
                    checks.append(
                        ValidationCheck(
                            field=field.name,
                            check="enum",
                            passed=True,
                        )
                    )

    except PydanticValidationError as e:
        # Record failed checks from Pydantic errors
        failed_fields: set[str] = set()
        for err in e.errors():
            field_path = ".".join(str(loc) for loc in err["loc"])
            failed_fields.add(field_path)
            checks.append(
                ValidationCheck(
                    field=field_path,
                    check="constraint",
                    passed=False,
                    message=_pydantic_message(err, entity_type),
                )
            )

        # Record passed checks for fields that didn't fail
        for field in entity_spec.fields:
            if field.name in nested_field_names:
                continue
            if field.name not in fields_to_check:
                continue
            if field.name in failed_fields:
                continue

            checks.append(
                ValidationCheck(
                    field=field.name,
                    check="type",
                    passed=True,
                )
            )

    # 2. Custom rule validation from profile spec
    engine = create_engine_for_entity(entity_type, version, profile=profile)
    checks.extend(engine.validate_with_report(data))

    return checks
