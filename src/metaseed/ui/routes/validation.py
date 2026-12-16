"""Validation routes for form validation.

Provides routes for validating form data against profile specs.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, TypedDict

from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from metaseed.forms import row_values
from metaseed.specs.loader import SpecLoader, SpecLoadError
from metaseed.validators.api import EntityChecks
from metaseed.validators.tree import walk_records

from ..helpers import collect_form_values

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI

    from metaseed.specs.schema import Constraints, EntitySpec

    from ..state import AppState

logger = logging.getLogger(__name__)


class ValidationRule(TypedDict):
    """A validation rule displayed to the user."""

    name: str
    description: str


class ValidationError(TypedDict):
    """A validation error to display to the user."""

    field: str
    message: str
    rule: str


class ValidationCheckResult(TypedDict):
    """A validation check result to display to the user."""

    field: str
    check: str
    passed: bool
    message: str | None


def _describe_constraints(constraints: Constraints) -> list[str]:
    """Build human-readable descriptions of field constraints.

    Args:
        constraints: The field constraints to describe.

    Returns:
        List of constraint descriptions.
    """
    parts = []
    if constraints.min_length is not None:
        parts.append(f"min length: {constraints.min_length}")
    if constraints.max_length is not None:
        parts.append(f"max length: {constraints.max_length}")
    if constraints.minimum is not None:
        parts.append(f"min: {constraints.minimum}")
    if constraints.maximum is not None:
        parts.append(f"max: {constraints.maximum}")
    if constraints.pattern:
        parts.append("pattern")
    if constraints.enum:
        parts.append(f"enum ({len(constraints.enum)} values)")
    return parts


def _get_validation_rules_for_entity(
    entity_type: str, profile: str, version: str
) -> list[ValidationRule]:
    """Get list of validation rules that apply to an entity.

    Args:
        entity_type: Entity name.
        profile: Profile name.
        version: Profile version.

    Returns:
        List of ValidationRule dicts with name and description.
    """
    rules: list[ValidationRule] = []
    loader = SpecLoader(profile=profile)

    # Get entity spec for field constraints
    try:
        entity_spec = loader.load_entity(entity_type, version)

        # Add required fields rule
        required_fields = [f.name for f in entity_spec.get_required_fields()]
        if required_fields:
            rules.append(
                ValidationRule(
                    name=f"{entity_type}: Required fields",
                    description=", ".join(required_fields),
                )
            )

        # Add field constraints
        for field in entity_spec.fields:
            if field.constraints:
                constraint_parts = _describe_constraints(field.constraints)
                if constraint_parts:
                    rules.append(
                        ValidationRule(
                            name=f"{entity_type}.{field.name}",
                            description=", ".join(constraint_parts),
                        )
                    )
    except FileNotFoundError:
        logger.debug("Entity spec not found: %s", entity_type)
    except SpecLoadError:
        logger.debug("Failed to load entity spec: %s", entity_type, exc_info=True)

    # Get profile validation rules
    try:
        profile_spec = loader.load_profile(version, profile)
        if profile_spec:
            rules.extend(
                ValidationRule(
                    name=f"{entity_type}: {rule_spec.name}",
                    description=rule_spec.description or "Custom validation rule",
                )
                for rule_spec in profile_spec.validation_rules
                if _rule_applies_to_entity(rule_spec.applies_to, entity_type)
            )
    except FileNotFoundError:
        logger.debug("Profile spec not found: %s v%s", profile, version)
    except SpecLoadError:
        logger.debug("Failed to load profile spec: %s", profile, exc_info=True)

    return rules


def _rule_applies_to_entity(applies_to: str | list[str], entity_type: str) -> bool:
    """Check if a validation rule applies to an entity type.

    Args:
        applies_to: Rule's applies_to value ("all", entity name, or list).
        entity_type: Entity type to check.

    Returns:
        True if the rule applies to this entity.
    """
    entity_lower = entity_type.lower()
    if applies_to == "all":
        return True
    if isinstance(applies_to, list):
        return any(e.lower() == entity_lower for e in applies_to)
    return applies_to.lower() == entity_lower


def _validate_entity_deep(
    values: dict[str, Any],
    entity_type: str,
    profile: str,
    version: str,
) -> tuple[list[ValidationError], list[ValidationRule], list[ValidationCheckResult]]:
    """Validate an entity and every entity nested in it, with the checks it passed.

    The one per-record check (``EntityChecks.report``) over the one walk
    (``walk_records``), as every other validator runs them (#727).

    Args:
        values: Entity data to validate.
        entity_type: Entity type name.
        profile: Profile name.
        version: Profile version.

    Returns:
        Tuple of (error_list, rules_list, checks_list).
    """
    error_list: list[ValidationError] = []
    check_list: list[ValidationCheckResult] = []
    rules: list[ValidationRule] = []
    checks = EntityChecks(profile, version)
    loader = SpecLoader(profile=profile)
    described: set[str] = set()

    def spec_of(record_type: str) -> EntitySpec:
        return loader.load_entity(record_type, version)

    def visit(record: dict[str, Any], record_type: str, path: str) -> None:
        if record_type not in described:
            described.add(record_type)
            # The rules are named by the spec's own name, not the walk's key.
            try:
                shown = spec_of(record_type).name
            except (FileNotFoundError, SpecLoadError):
                shown = record_type
            rules.extend(
                rule
                for rule in _get_validation_rules_for_entity(shown, profile, version)
                if rule not in rules
            )
        for check in checks.report(record, record_type):
            field = f"{path}.{check.field}" if path else check.field
            check_list.append(
                ValidationCheckResult(
                    field=field,
                    check=check.check,
                    passed=check.passed,
                    message=check.message,
                )
            )
            if not check.passed:
                error_list.append(
                    ValidationError(
                        field=field,
                        message=check.message or f"{check.check} check failed",
                        rule=check.check,
                    )
                )

    walk_records(values, entity_type, spec_of, visit)
    return error_list, rules, check_list


def register_validation_routes(
    app: FastAPI,
    templates: Jinja2Templates,
    get_state: Callable[[], AppState],
) -> None:
    """Register validation routes on the FastAPI app.

    Args:
        app: FastAPI application instance.
        templates: Jinja2Templates instance.
        get_state: Callable returning AppState.
    """

    @app.post("/validate", response_class=HTMLResponse)
    async def validate_form(request: Request) -> HTMLResponse:
        """Validate form data against profile spec including all nested entities."""
        state = get_state()
        form_data = await request.form()
        entity_type = form_data.get("_entity_type")

        if not entity_type or not isinstance(entity_type, str):
            return templates.TemplateResponse(
                request,
                "components/validation_result.html",
                {
                    "valid": False,
                    "errors": [
                        ValidationError(
                            field="_entity_type",
                            message="Entity type is required",
                            rule="required",
                        )
                    ],
                    "rules": [],
                },
            )

        facade = state.get_or_create_facade()
        try:
            helper = getattr(facade, entity_type)
        except AttributeError:
            return templates.TemplateResponse(
                request,
                "components/validation_result.html",
                {
                    "valid": False,
                    "errors": [
                        ValidationError(
                            field="_entity_type",
                            message=f"Unknown entity type: {entity_type}",
                            rule="error",
                        )
                    ],
                    "rules": [],
                },
            )
        values = collect_form_values(dict(form_data), helper)

        # Add nested items from state
        for field_name, items in state.current_nested_items.items():
            if items:
                values[field_name] = [row_values(item) for item in items]

        # Perform deep validation of entity and all nested entities
        error_list, rules, check_list = _validate_entity_deep(
            values, entity_type, state.profile, facade.version
        )

        return templates.TemplateResponse(
            request,
            "components/validation_result.html",
            {
                "valid": len(error_list) == 0,
                "errors": error_list,
                "rules": rules,
                "checks": check_list,
            },
        )
