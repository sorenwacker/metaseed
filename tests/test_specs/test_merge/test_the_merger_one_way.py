"""The merger takes an injected loader, versions numerically, refuses one way (#783).

Three review notes: ``merge`` took no loader although ``compare`` did, and went
through a second module-level merge function; the merged format version was a
string ``max``; and a strategy's refusal left a conflicting field unresolved
but silently took an identical or one-sided field from the first profile.
"""

from __future__ import annotations

import inspect
from typing import Self

from metaseed.specs.merge import FieldDiff, SpecMerger, merge, merger
from metaseed.specs.merge.strategies import FirstWinsStrategy
from metaseed.specs.schema import FieldSpec, ProfileSpec


def _spec(name: str, spec_version: str, *, title_required: bool) -> ProfileSpec:
    return ProfileSpec.model_validate(
        {
            "name": name,
            "version": "1.0",
            "spec_version": spec_version,
            "root_entity": "S",
            "entities": {
                "S": {
                    "fields": [
                        {"name": "code", "type": "string", "is_identifier": True},
                        {"name": "title", "type": "string", "required": title_required},
                    ]
                }
            },
        }
    )


class _Loader:
    """Serves in-memory profiles, by name."""

    def __init__(self: Self, specs: dict[str, ProfileSpec]) -> None:
        self._specs = specs

    def load_profile(self: Self, version: str, profile: str) -> ProfileSpec:
        return self._specs[profile]


class _Refuses(FirstWinsStrategy):
    """A strategy that refuses every field."""

    @property
    def name(self: Self) -> str:
        return "refuses"

    def resolve_field(
        self: Self, field_diff: FieldDiff, profile_order: list[str]
    ) -> FieldSpec:
        raise ValueError("refused")


PROFILES = [("a", "1.0"), ("b", "1.0")]


def test_merge_reads_the_profiles_its_loader_serves() -> None:
    loader = _Loader(
        {
            "a": _spec("a", "0.9", title_required=True),
            "b": _spec("b", "0.9", title_required=False),
        }
    )

    result = merge(profiles=PROFILES, loader=loader)

    assert result.source_profiles == ["a/1.0", "b/1.0"]


def test_there_is_one_merge_function() -> None:
    assert not hasattr(merger, "merge") or not inspect.isfunction(merger.merge)


def test_the_format_version_is_the_numerically_highest() -> None:
    loader = _Loader(
        {
            "a": _spec("a", "0.10", title_required=True),
            "b": _spec("b", "0.9", title_required=True),
        }
    )

    result = SpecMerger(loader=loader).merge(PROFILES)

    assert result.merged_profile.spec_version == "0.10"


def test_a_refused_field_is_unresolved_whatever_its_difference() -> None:
    b = _spec("b", "0.9", title_required=False)
    b.entities["S"].fields.append(FieldSpec(name="extra", type="string"))
    loader = _Loader({"a": _spec("a", "0.9", title_required=True), "b": b})

    result = SpecMerger(loader=loader).merge(PROFILES, strategy=_Refuses())

    assert result.merged_profile.entities["S"].fields == []
    assert sorted(d.field_name for d in result.unresolved_conflicts) == [
        "code",
        "extra",
        "title",
    ]
