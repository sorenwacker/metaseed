"""A profile that is there but cannot be read is not reported as missing.

Review findings 13, 31 and 36:

- ``MetaseedClient(profile, version)`` turned every load failure into
  ``ProfileNotFoundError``: an installed profile with a field of an unknown type
  sent its author looking for a missing profile.
- ``save_spec`` let the loader's ``SpecLoadError`` out of its breaking-change
  check when the stored version no longer loads; its callers catch
  ``ValueError`` only, so the MCP tool and the CLI crashed.
- A LinkML profile of the wrong shape (``classes`` a list) escaped as an
  ``AttributeError`` that no caller handles.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from metaseed import MetaseedClient
from metaseed.api.errors import InvalidSpecError, ProfileNotFoundError
from metaseed.paths import get_user_specs_dir
from metaseed.specs.loader import SpecLoadError, parse_profile_text
from metaseed.specs.persistence import save_spec
from metaseed.specs.schema import ProfileSpec
from metaseed.specs.spec_yaml import load_spec_yaml

VALID = """\
name: test-mine
version: '1.0'
root_entity: X
entities:
  X:
    fields:
      - name: a
        type: string
"""
UNKNOWN_TYPE = VALID.replace("type: string", "type: nosuchtype")


def _install(text: str, filename: str = "profile.yaml") -> Path:
    path = get_user_specs_dir() / "test-mine" / "1.0" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_an_invalid_profile_is_reported_as_invalid_with_its_reason() -> None:
    _install(UNKNOWN_TYPE)

    with pytest.raises(InvalidSpecError, match=r"nosuchtype|Input should be"):
        MetaseedClient("test-mine", "1.0")


def test_a_profile_stored_in_both_formats_is_reported_as_such() -> None:
    _install(VALID)
    _install(VALID, "profile.linkml.yaml")

    with pytest.raises(InvalidSpecError, match="holds both"):
        MetaseedClient("test-mine", "1.0")


def test_a_missing_profile_is_still_not_found() -> None:
    with pytest.raises(ProfileNotFoundError):
        MetaseedClient("test-nowhere", "1.0")


def test_a_linkml_profile_of_the_wrong_shape_is_a_load_error() -> None:
    with pytest.raises(SpecLoadError):
        parse_profile_text(
            "name: x\nversion: '1.0'\nclasses: [A]\n",
            Path("profile.linkml.yaml"),
            "x",
        )


def test_saving_over_a_stored_version_that_does_not_load_is_a_refusal() -> None:
    stored = _install(UNKNOWN_TYPE)
    spec = ProfileSpec.model_validate(load_spec_yaml(VALID))

    with pytest.raises(ValueError, match="does not load"):
        save_spec(spec, "test-mine")

    assert stored.read_text() == UNKNOWN_TYPE, "nothing was written"
