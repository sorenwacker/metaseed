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

from metaseed.seek.model_export import type_definitions

from .test_model_export import (
    _INSTALLED_NESTED,
    _PARAMS,
    _VOCABULARIES,
    _profile,
    _Seek,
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
