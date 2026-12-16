"""The merge package's descriptions match what it does (#787).

``FieldDiff.values`` was described as profile -> value, ``MIN_PROFILES`` as the
minimum for a comparison, and ``_attribute_changes`` took ``Any``. These tests
pin the behaviour the descriptions now state.
"""

from __future__ import annotations

import inspect
import typing
from typing import Self

import pytest

from metaseed.specs.merge import FieldDiff, compare, merge, merger
from metaseed.specs.merge.visualizer import _attribute_changes
from metaseed.specs.schema import ProfileSpec


def _spec(name: str, *, required: bool) -> ProfileSpec:
    return ProfileSpec.model_validate(
        {
            "name": name,
            "version": "1.0",
            "root_entity": "S",
            "entities": {
                "S": {
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True},
                        {"name": "title", "type": "string", "required": required},
                    ]
                }
            },
        }
    )


class _Loader:
    def __init__(self: Self) -> None:
        self._specs = {"a": _spec("a", required=True), "b": _spec("b", required=False)}

    def load_profile(self: Self, version: str, profile: str) -> ProfileSpec:
        return self._specs[profile]


def test_values_map_each_attribute_to_each_profiles_value() -> None:
    result = compare([("a", "1.0"), ("b", "1.0")], loader=_Loader())
    title = next(
        fd for fd in result.entity_diffs[0].field_diffs if fd.field_name == "title"
    )

    assert title.values == {"required": {"a/1.0": True, "b/1.0": False}}
    assert (
        "attribute"
        in (FieldDiff.__doc__ or "").split("values:", 1)[1].split("\n", 1)[0]
    )
    assert (
        typing.get_type_hints(FieldDiff)["values"] == dict[str, dict[str, typing.Any]]
    )


def test_compare_takes_one_profile_and_merge_two() -> None:
    assert compare([("a", "1.0")], loader=_Loader()).profiles == ["a/1.0"]
    with pytest.raises(ValueError, match="At least 2"):
        merge(profiles=[("a", "1.0")], loader=_Loader())
    constant_doc = (
        inspect.getsource(merger).split("MIN_PROFILES = 2", 1)[1].split('"""')[1]
    )
    assert "A comparison" not in constant_doc


def test_attribute_changes_reads_a_field_diff() -> None:
    assert typing.get_type_hints(_attribute_changes)["fd"] is FieldDiff
