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

from metaseed.seek.model_export import read_instance, type_definitions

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


def test_the_fair_data_station_types_of_the_profile_version_are_found() -> None:
    from metaseed.seek.model_export import fair_data_station_types

    seek = _Seek([_FDS_STUDY, _OTHER_VERSION], _VOCABULARIES)
    profile = _profile()
    definitions = type_definitions(profile)

    found = fair_data_station_types(profile, read_instance(seek, definitions))

    assert [(t.title, t.type_ids) for t in found] == [
        ("FDS Study - test-model 1.3.0", ("41",))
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
    assert "FDS Study - test-model 1.3.0 (id 41)" in text
    assert "the sync fills" in text


def test_check_seek_lists_no_fair_data_station_types_where_there_are_none(
    tmp_path: Path, monkeypatch
) -> None:
    client = _web(tmp_path, monkeypatch, _Seek(_INSTALLED_NESTED, _VOCABULARIES))

    listing = client.get("/seek/extended-metadata", params=_PARAMS).text

    assert 'data-testid="seek-emt-fds"' not in listing
