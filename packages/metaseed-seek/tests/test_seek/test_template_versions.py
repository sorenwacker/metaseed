"""A Template is found by a title that carries its version, and never chosen among several (#499).

SEEK lists Templates newest first and shows a Template's version only on its web
page. With titles that carried no version, the lookup kept the oldest of two
same-titled Templates, so installing corrected Templates left the sync using the
old ones. See docs/guides/seek-export.md, *Install the ISA Templates*.
"""

from __future__ import annotations

import pytest

from metaseed.seek.sync import sync_dataset_to_seek
from metaseed.seek.templates import (
    AmbiguousTemplateError,
    find_template_id,
    template_titles,
    to_isa_template_json,
)
from metaseed.specs.loader import SpecLoader

from .test_push_requires_titles import _dataset
from .test_sync import _FakeSeek


def _profile(name: str = "seek-ready-template", version: str = "3.0"):
    return SpecLoader().load_profile(version, name)


def test_the_download_titles_each_template_with_the_profile_version() -> None:
    names = [t["metadata"]["name"] for t in to_isa_template_json(_profile())["data"]]

    assert names
    assert all(name.endswith(" (3.0)") for name in names), names


def test_a_template_bound_entity_keeps_the_title_its_profile_names() -> None:
    """The instance installed that Template under its own title; no version is added."""
    from .test_template_bound import _profile as bound_profile

    profile = bound_profile()
    source = profile.entities["Source"]

    assert template_titles(profile, "study source", source) == ("CropXR source",)
    names = [t["metadata"]["name"] for t in to_isa_template_json(profile)["data"]]
    assert "CropXR source" in names


def test_the_versioned_title_is_preferred_and_the_old_one_still_found() -> None:
    titles = template_titles(_profile(), "study source")

    assert titles == (
        "seek-ready-template study source (3.0)",
        "seek-ready-template study source",
    )
    both = {titles[0]: ["31"], titles[1]: ["133"]}
    assert find_template_id(both, titles) == "31"
    assert find_template_id({titles[1]: ["133"]}, titles) == "133"
    assert find_template_id({}, titles) is None


def test_a_title_several_templates_carry_is_refused_naming_them() -> None:
    titles = template_titles(_profile(), "study source")

    with pytest.raises(AmbiguousTemplateError) as raised:
        find_template_id({titles[0]: ["29", "133"]}, titles)

    assert raised.value.title == titles[0]
    assert raised.value.ids == ("29", "133")
    assert "29" in str(raised.value) and "133" in str(raised.value)


def test_the_sync_stops_before_writing_when_a_template_title_is_ambiguous() -> None:
    profile = _profile()
    wanted = [t["metadata"]["name"] for t in to_isa_template_json(profile)["data"]]
    installed = {title: [str(i)] for i, title in enumerate(wanted, start=1)}
    installed[wanted[0]] = ["29", "133"]
    seek = _FakeSeek(installed_templates=installed)

    result = sync_dataset_to_seek(
        seek, _dataset({"title": "A study", "identifier": "S1"}), project_id="1"
    )

    assert seek.calls == [], "the push wrote to SEEK"
    messages = [m for _, m in result.errors]
    assert any(wanted[0] in m and "29" in m and "133" in m for m in messages), messages


def test_the_sync_uses_templates_installed_before_titles_carried_a_version() -> None:
    profile = _profile()
    wanted = [t["metadata"]["name"] for t in to_isa_template_json(profile)["data"]]
    old_titles = {
        title.removesuffix(" (3.0)"): [str(i)] for i, title in enumerate(wanted)
    }
    seek = _FakeSeek(installed_templates=old_titles)

    result = sync_dataset_to_seek(
        seek, _dataset({"title": "A study", "identifier": "S1"}), project_id="1"
    )

    assert not [m for key, m in result.errors if key.startswith("template:")], (
        result.errors
    )


def test_each_download_template_is_reported_as_the_push_finds_it() -> None:
    """A host asking which Templates are installed gets the push's answer (hub #350).

    A Template installed from an older download, under the title without the
    version, is installed; a title several Templates carry is ambiguous, with
    their ids; a title no Template carries is missing.
    """
    from metaseed.seek.templates import installed_templates

    profile = _profile()
    names = [t["metadata"]["name"] for t in to_isa_template_json(profile)["data"]]
    old, doubled, *absent = names
    ids = {old.removesuffix(" (3.0)"): ["7"], doubled: ["8", "9"]}

    found = installed_templates(profile, ids)

    assert [t.title for t in found] == names
    assert (found[0].template_id, found[0].ambiguous) == ("7", None)
    assert found[1].template_id is None
    assert found[1].ambiguous is not None and found[1].ambiguous.ids == ("8", "9")
    assert [(t.template_id, t.ambiguous) for t in found[2:]] == [(None, None)] * len(
        absent
    )
