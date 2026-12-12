"""The SEEK page's two routes to Extended Metadata Types (#528, #529).

The JSON route keeps the profile's types, vocabularies and nested types, but a
type's file names its nested types by their ids on the connected SEEK, so the
setup takes two upload rounds, and each file name carries its round. The FAIR
Data Station route is one upload of the model .ttl, from which SEEK builds flat
types of its own title (``FDS <Level> - <profile> <version>``), every attribute
a String. See docs/guides/seek-export.md, *Install the Extended Metadata Types*.
"""

from __future__ import annotations

import re
from pathlib import Path

from metaseed.seek.model_export import (
    fair_data_station_types,
    read_instance,
    type_definitions,
)
from metaseed.seek.naming import namespace_iri, property_iris

from .test_model_export import (
    _INSTALLED_NESTED,
    _PARAMS,
    _VOCABULARIES,
    _profile,
    _Seek,
    _top,
    _web,
)


def test_each_file_name_carries_its_upload_round() -> None:
    names = {d.title: d.filename for d in type_definitions(_profile())}

    # Round 1: the nested types, and a type that links none.
    assert names["location"] == "1-nested_location.json"
    assert names["data_access_protocol"] == "1-nested_data_access_protocol.json"
    assert names["Test assay 1.3.0"] == "1-test_assay_1_3_0.json"
    # Round 2: a type that links a nested type, whose file needs its id.
    assert names["Test study 1.3.0"] == "2-test_study_1_3_0.json"


def test_the_files_sort_in_upload_order() -> None:
    definitions = type_definitions(_profile())
    by_name = sorted(definitions, key=lambda d: d.filename)

    rounds = [d.upload_round for d in by_name]
    assert rounds == sorted(rounds)
    assert by_name[-1].title == "Test study 1.3.0"


def test_check_seek_names_the_rounds_and_each_type_s_round(
    tmp_path: Path, monkeypatch
) -> None:
    client = _web(tmp_path, monkeypatch, _Seek(_INSTALLED_NESTED, _VOCABULARIES))

    listing = client.get("/seek/extended-metadata", params=_PARAMS).text

    rounds = re.search(
        r'data-testid="seek-emt-rounds"[^>]*>(.*?)</p>', listing, re.DOTALL
    )
    assert rounds is not None
    text = " ".join(rounds.group(1).split())
    assert "Round 1" in text and "Round 2" in text
    assert "Check SEEK" in text
    rows = listing.split("<tr>")
    study = next(r for r in rows if "<td>Test study 1.3.0</td>" in r)
    assert 'data-testid="seek-emt-round">2<' in study
    assert "Download 2-test_study_1_3_0.json" in study
    assay = next(r for r in rows if "<td>Test assay 1.3.0</td>" in r)
    assert 'data-testid="seek-emt-round">1<' in assay


def _route(page: str, testid: str) -> str:
    match = re.search(
        rf'<div[^>]*data-testid="{testid}"[^>]*>(.*?)<!-- /{testid} -->',
        page,
        re.DOTALL,
    )
    assert match is not None, testid
    return " ".join(match.group(1).split())


def test_the_page_offers_both_routes_the_json_one_first(
    tmp_path: Path, monkeypatch
) -> None:
    page = _web(tmp_path, monkeypatch, _Seek()).get("/seek").text

    assert page.index('data-testid="seek-emt-route-json"') < page.index(
        'data-testid="seek-emt-route-fds"'
    )
    json_route = _route(page, "seek-emt-route-json")
    assert "JSON file" in json_route
    assert "two rounds" in json_route
    assert "nested types" in json_route


def test_the_fair_data_station_route_says_it_builds_a_flat_model(
    tmp_path: Path, monkeypatch
) -> None:
    page = _web(tmp_path, monkeypatch, _Seek()).get("/seek").text

    fds = _route(page, "seek-emt-route-fds")
    assert "FAIR Data Station RDF file" in fds
    assert "FAIR DS TTL" not in page
    assert "one upload" in fds
    assert "FDS Study - " in fds and "FDS Assay - " in fds
    assert "every attribute a String" in fds
    assert "no Controlled Vocabularies" in fds and "no nested types" in fds
    # SEEK hides the tab until an administrator enables the feature.
    assert "enabled" in fds and "FAIR Data Station" in fds
    assert (
        'data-testid="seek-model-ttl"'
        in page.split('data-testid="seek-emt-route-fds"')[1]
    )


_FDS_STUDY = _top(
    "41",
    "FDS Study - test-model 1.3.0",
    "Study",
    [("study_id", "String", None, None), ("site_latitude", "String", None, None)],
)
_OTHER_VERSION = _top("42", "FDS Study - test-model 1.2.0", "Study", [])


def _found(*types) -> list[tuple[str, str, str, str]]:
    profile = _profile()
    instance = read_instance(
        _Seek(list(types), _VOCABULARIES), type_definitions(profile)
    )
    return [
        (t.level, t.title, t.type_id, t.found_by)
        for t in fair_data_station_types(profile, instance)
    ]


def test_the_fair_data_station_types_of_the_profile_version_are_found() -> None:
    assert _found(_FDS_STUDY, _OTHER_VERSION) == [
        ("Study", "FDS Study - test-model 1.3.0", "41", "title")
    ]


# The profile's Study-level SEEK fields, which the model .ttl gives the Study.
_STUDY_FIELDS = (
    "study_id",
    "site_latitude",
    "cultural_practices",
    "access_commercial_use",
    "access_teaching_use",
)


def _fds(
    type_id: str, title: str, names: tuple[str, ...], *, enabled: bool = True
) -> dict:
    """A Study type SEEK built from a .ttl: String attributes with their PIDs."""
    built = _top(type_id, title, "Study", [(n, "String", None, None) for n in names])
    for attribute in built["attributes"]:
        title = attribute["title"]
        attribute["pid"] = property_iris(_profile()).get(title) or namespace_iri(
            _profile(), title
        )
    built["enabled"] = enabled
    return built


def test_a_fair_data_station_type_is_found_by_its_attributes_whatever_its_title() -> (
    None
):
    # SEEK reuses an installed type with the same attribute PIDs, built for
    # another profile or version or renamed, and creates none of the profile's
    # title (#607).
    reused = _fds("43", "FDS Study - another-model 2.0", _STUDY_FIELDS)

    assert _found(reused) == [
        ("Study", "FDS Study - another-model 2.0", "43", "attributes")
    ]


def test_a_type_with_other_attributes_or_disabled_is_not_found_by_attributes() -> None:
    one_more = _fds("44", "FDS Study - wider 1.0", (*_STUDY_FIELDS, "extra"))
    one_less = _fds("45", "FDS Study - narrower 1.0", _STUDY_FIELDS[:-1])
    disabled = _fds("46", "FDS Study - off 1.0", _STUDY_FIELDS, enabled=False)

    assert _found(one_more, one_less, disabled) == []


def test_of_several_matching_types_the_profile_s_title_then_the_newest_is_found() -> (
    None
):
    other = _fds("47", "FDS Study - another-model 2.0", _STUDY_FIELDS)
    own = _fds("48", "FDS Study - test-model 1.3.0", _STUDY_FIELDS)
    newer = _fds("49", "FDS Study - third-model 1.0", _STUDY_FIELDS)

    assert _found(other, own, newer) == [
        ("Study", "FDS Study - test-model 1.3.0", "48", "attributes")
    ]
    assert _found(other, newer) == [
        ("Study", "FDS Study - third-model 1.0", "49", "attributes")
    ]


def test_a_type_found_by_attributes_wins_over_one_of_the_title_with_others() -> None:
    # An upload of an earlier version of the file leaves a type of the title
    # with other attributes; a type with the profile's PIDs is the one to fill.
    stale = _fds("50", "FDS Study - test-model 1.3.0", _STUDY_FIELDS[:2])
    current = _fds("51", "FDS Study - another-model 2.0", _STUDY_FIELDS)

    assert _found(stale, current) == [
        ("Study", "FDS Study - another-model 2.0", "51", "attributes")
    ]


def test_check_seek_lists_the_fair_data_station_types_the_sync_fills(
    tmp_path: Path, monkeypatch
) -> None:
    seek = _Seek([*_INSTALLED_NESTED, _FDS_STUDY], _VOCABULARIES)
    client = _web(tmp_path, monkeypatch, seek)

    listing = client.get("/seek/extended-metadata", params=_PARAMS).text

    block = re.search(
        r'data-testid="seek-emt-fds"[^>]*>(.*?)</div>', listing, re.DOTALL
    )
    assert block is not None
    text = " ".join(block.group(1).split())
    assert "Study: FDS Study - test-model 1.3.0 (id 41), found by its title" in text
    assert "the sync fills" in text


def test_check_seek_names_a_type_it_found_by_its_attributes(
    tmp_path: Path, monkeypatch
) -> None:
    reused = _fds("43", "FDS Study - another-model 2.0", _STUDY_FIELDS)
    client = _web(
        tmp_path, monkeypatch, _Seek([*_INSTALLED_NESTED, reused], _VOCABULARIES)
    )

    listing = client.get("/seek/extended-metadata", params=_PARAMS).text

    block = re.search(
        r'data-testid="seek-emt-fds"[^>]*>(.*?)</div>', listing, re.DOTALL
    )
    assert block is not None
    text = " ".join(block.group(1).split())
    assert (
        "Study: FDS Study - another-model 2.0 (id 43), found by its attributes" in text
    )


def test_check_seek_lists_no_fair_data_station_types_where_there_are_none(
    tmp_path: Path, monkeypatch
) -> None:
    client = _web(tmp_path, monkeypatch, _Seek(_INSTALLED_NESTED, _VOCABULARIES))

    listing = client.get("/seek/extended-metadata", params=_PARAMS).text

    assert 'data-testid="seek-emt-fds"' not in listing
