"""Live term checks skip when the Ontology Lookup Service did not answer.

A term check reports a term nobody could look up as *not checked*, never as
wrong (#702). During an outage a live test's findings then hold a
``not_checked`` finding its assertion does not expect, and the test failed as if
the plugin were broken: metaseed-metabolights was held back from 0.97.0 that
way. :func:`answered` skips the test instead. The release holds a plugin back on
a skipped test as on a failed one, so what is published does not change.

``tests/test_live_term_checks_skip_an_outage.py`` fails on a live test that
checks terms without it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from metaseed.validators.base import Kind

if TYPE_CHECKING:
    from metaseed.validators.base import ValidationError


def answered(findings: list[ValidationError]) -> list[ValidationError]:
    """The findings of a live term check, once every term in them was looked up.

    Args:
        findings: What a check against the live service reported.

    Returns:
        The findings, unchanged.

    Raises:
        pytest.skip.Exception: A finding says a term could not be checked.
    """
    if any(finding.kind is Kind.NOT_CHECKED for finding in findings):
        pytest.skip("the Ontology Lookup Service did not answer")
    return findings
