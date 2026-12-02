"""A breaking edit to a profile version a saved dataset uses is refused.

A user profile could be edited in place under the same version, so a dataset
made with it quietly stopped matching the profile it names: a local CropXR
dataset held 540 values under a field its profile version no longer had.
Saving now refuses a breaking change to a version a saved dataset uses, and
names the version to save as instead (docs/api/schema-specs.md, *Where the
rules are enforced*).
"""

from __future__ import annotations

import pytest

from metaseed.repositories.dataset_repository import DatasetData
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.specs import persistence
from metaseed.specs.schema import ProfileSpec

NAME = "test-versioned"


@pytest.fixture(autouse=True)
def _specs_dir(tmp_path, monkeypatch):
    base = tmp_path / "custom_specs"
    base.mkdir()
    monkeypatch.setattr(persistence, "get_custom_specs_dir", lambda: base)


def _spec(*fields: str, version: str = "1.0") -> ProfileSpec:
    return ProfileSpec.model_validate(
        {
            "name": NAME,
            "version": version,
            "root_entity": "Study",
            "entities": {
                "Study": {
                    "fields": [
                        {
                            "name": "study_id",
                            "type": "string",
                            "required": True,
                            "is_identifier": True,
                        },
                        *({"name": f, "type": "string"} for f in fields),
                    ]
                }
            },
        }
    )


def _dataset_uses(version: str) -> None:
    FilesystemDatasetRepository().save(
        "test-uses-the-profile",
        DatasetData(name="test-uses-the-profile", profile=NAME, version=version),
    )


def test_a_removed_field_is_refused_while_a_dataset_uses_the_version() -> None:
    persistence.save_spec(_spec("title", "factor_values"))
    _dataset_uses("1.0")

    with pytest.raises(persistence.BreakingChangeToUsedVersionError) as refused:
        persistence.save_spec(_spec("title"))

    message = str(refused.value)
    assert "factor_values" in message
    assert "test-uses-the-profile" in message
    assert "2.0" in message
    assert isinstance(refused.value, ValueError)


def test_the_refused_edit_saves_as_the_next_major_version() -> None:
    persistence.save_spec(_spec("title", "factor_values"))
    _dataset_uses("1.0")

    path = persistence.save_spec(_spec("title", version="2.0"))

    assert path.parent.name == "2.0"


def test_a_version_no_dataset_uses_stays_editable() -> None:
    persistence.save_spec(_spec("title", "factor_values"))
    _dataset_uses("0.9")

    path = persistence.save_spec(_spec("title"))

    assert "factor_values" not in path.read_text()


def test_a_compatible_change_saves_in_place() -> None:
    persistence.save_spec(_spec("title"))
    _dataset_uses("1.0")

    path = persistence.save_spec(_spec("title", "notes"))

    assert "notes" in path.read_text()
