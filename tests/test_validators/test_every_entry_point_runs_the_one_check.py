"""Every validation entry point runs one per-record check and one tree walk.

The public ``metaseed.validate()`` walked nested records with a recursion of its
own (``_validate_nested``) and kept a second inline copy of the per-record
checks for ``cascade=False``, beside ``EntityChecks`` and the dataset
validator's walk (#727, part B). Three copies agree only until one of them is
changed. See docs/api/validators.md, "Validating many records".
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml

from metaseed import MetaseedClient
from metaseed.validators import DatasetValidator, validate
from metaseed.validators.api import EntityChecks, validate_entity
from tests.test_examples import get_all_example_files

INVESTIGATION = {
    "unique_id": "INV-1",
    "title": "T",
    "studies": [{"unique_id": "STU-1", "title": "S"}],
}


@pytest.fixture
def checked(monkeypatch) -> list[str]:
    """The entity types ``EntityChecks.findings`` was asked about, in order."""
    seen: list[str] = []
    original = EntityChecks.findings

    def recording(self, data, entity_type, entity_spec=None):
        seen.append(entity_type)
        return original(self, data, entity_type, entity_spec)

    monkeypatch.setattr(EntityChecks, "findings", recording)
    return seen


def _client_validate() -> None:
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    client.create_entity(
        "Study", {"unique_id": "STU-1", "title": "S"}, parent_id=inv.id
    )
    client.validate()


def _check(tmp_path) -> None:
    path = tmp_path / "investigation.yaml"
    path.write_text(yaml.safe_dump({"_type": "Investigation", **INVESTIGATION}))
    DatasetValidator("miappe", "1.2").validate_file(path)


ENTRY_POINTS: dict[str, Any] = {
    "validate": lambda _: validate(INVESTIGATION, "investigation", "1.2", "miappe"),
    "validate without cascade": lambda _: validate(
        INVESTIGATION, "investigation", "1.2", "miappe", cascade=False
    ),
    "validate_entity": lambda _: validate_entity(
        INVESTIGATION, "Investigation", "miappe", "1.2"
    ),
    "MetaseedClient.validate": lambda _: _client_validate(),
    "check": _check,
}


@pytest.mark.parametrize("entry_point", sorted(ENTRY_POINTS))
def test_the_entry_point_checks_each_record_through_entity_checks(
    entry_point, checked, tmp_path
) -> None:
    ENTRY_POINTS[entry_point](tmp_path)

    names = [name.lower() for name in checked]
    assert "investigation" in names
    if entry_point not in ("validate without cascade", "validate_entity"):
        assert "study" in names, names


@pytest.mark.parametrize(
    ("profile", "version", "path"),
    get_all_example_files(),
    ids=lambda value: str(value).rsplit("/", 1)[-1],
)
def test_validate_and_check_report_the_same_records(profile, version, path) -> None:
    """Over every shipped example: the same errors on the same nested records."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    validator = DatasetValidator(profile, version)
    entity_type = (
        validator._detect_entity_type(data) or validator._default_entity_type()
    )

    def found(errors) -> list[tuple[str, str, str]]:
        return sorted((e.field, e.rule, e.message) for e in errors)

    assert found(validate(data, entity_type, version, profile)) == found(
        validator._validate_entity(data, entity_type)
    )
