"""A permissive write converts a value its field accepts and keeps the rest as typed (#851).

``skip_validation=True`` (every import, every form save) built the instance
with ``model_construct``, which stores values as given: a valid date stayed the
text ``"2024-01-02"``, and every dump warned that a ``date`` was a ``str``.
See docs/api/client.md, *Permissive Mode*.
"""

from __future__ import annotations

import warnings
from datetime import date

from metaseed.engine import EntityGraph


def _miappe() -> EntityGraph:
    return EntityGraph("miappe", "1.2")


def test_a_valid_value_is_stored_as_its_fields_type() -> None:
    profile = _miappe()

    investigation = profile.require_helper("Investigation").create(
        skip_validation=True, title="t", submission_date="2024-01-02"
    )
    study = profile.require_helper("Study").create(
        skip_validation=True, title="s", latitude="51.98"
    )

    assert investigation.submission_date == date(2024, 1, 2)
    assert study.latitude == 51.98


def test_a_value_the_field_does_not_accept_is_kept_as_typed() -> None:
    profile = _miappe()

    investigation = profile.require_helper("Investigation").create(
        skip_validation=True, title="t", public_release_date="soon"
    )
    study = profile.require_helper("Study").create(
        skip_validation=True, title="s", latitude="120"
    )

    assert investigation.public_release_date == "soon"
    # Out of the field's range: kept as typed, for validation to report.
    assert study.latitude == "120"


def test_a_converted_instance_dumps_without_warnings() -> None:
    investigation = (
        _miappe()
        .require_helper("Investigation")
        .create(skip_validation=True, title="t", submission_date="2024-01-02")
    )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        dumped = investigation.model_dump(mode="json", exclude_none=True)

    assert dumped["submission_date"] == "2024-01-02"
