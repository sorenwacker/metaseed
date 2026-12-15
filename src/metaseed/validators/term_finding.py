"""From a term verdict to a validation finding: one rule for every validator.

``check_term`` says whether a value is a term; a validator says what to report.
The dataset validator and the export CV checks once each read verdicts their
own way, and an OLS outage was a warning in one and nothing at all in the other
(#702). Both now ask :func:`term_finding`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from metaseed.services.term_check import Outcome
from metaseed.validators.base import Kind, ValidationError

if TYPE_CHECKING:
    from metaseed.services.term_check import TermVerdict


def term_finding(
    field_path: str, value: object, verdict: TermVerdict, *, rule: str
) -> ValidationError | None:
    """What a validator reports for one checked value.

    Args:
        field_path: Where the value sits, as the validator names fields.
        value: The value that was checked, for a message the verdict lacks.
        verdict: What :func:`~metaseed.services.term_check.check_term` found.
        rule: The validator's rule for a wrong value, e.g. ``ontology_term``.

    Returns:
        An error of kind ``value`` under ``rule`` when the value is not a term
        it may be; a finding of kind ``not_checked`` under ``{rule}_not_checked``
        when nobody could say; ``None`` when there is nothing to report -- a
        valid term, or a value the check does not apply to.
    """
    if verdict.is_problem:
        return ValidationError(
            field=field_path,
            message=verdict.message or f"'{value}' is not a known term",
            rule=rule,
        )
    if verdict.outcome is Outcome.NOT_CHECKED and verdict.message:
        return ValidationError(
            field=field_path,
            message=verdict.message,
            rule=f"{rule}_not_checked",
            kind=Kind.NOT_CHECKED,
        )
    return None
