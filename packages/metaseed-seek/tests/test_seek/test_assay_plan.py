"""A profile Assay is planned once; creation and reuse both follow the plan (#799).

A re-push that finds part of a profile Assay's chain on SEEK creates the
missing members. It used to create them as experimental assays of the default
type, without the record's Extended Metadata and in the Study's stream,
whatever the first push had given them (review R018). Streams were created
without the push's sharing level, so a shared Investigation held private
streams (review R019). See docs/guides/seek-export.md (the re-push and
sharing paragraphs).
"""

from __future__ import annotations

import ast
import copy
from pathlib import Path
from typing import Any

from metaseed import MetaseedClient
from metaseed.seek.sync import sync_dataset_to_seek

from .test_profile_streams import _dataset as _profile_stream_dataset
from .test_sync import _FakeSeek, _of_kind
from .test_template_bound import _SPEC, _holding

_TYPE_URI = "http://example.org/assay-type"
_MEMBER = "assay two (CropXR phenotyping data file)"


def _spec(*, combined: bool = False) -> dict[str, Any]:
    """The template-bound profile with an Assay that names its class, type and EMT.

    ``combined`` adds an entity under the Assay whose Input references the
    Study's sample collection, so the Assay becomes two chains.
    """
    spec = copy.deepcopy(_SPEC)
    assay = spec["entities"]["Assay"]
    assay["fields"][2:2] = [
        {"name": "assay_class", "type": "string"},
        {"name": "assay_type", "type": "string"},
    ]
    assay["seek"] = {"role": "Assay", "extended_metadata": "CropXR phenotyping assay"}
    if combined:
        spec["entities"]["Combined"] = {
            "fields": [
                {
                    "name": "Input",
                    "type": "string",
                    "isa_tag": "input",
                    "reference": "Unit",
                },
                {
                    "name": "file_name",
                    "type": "string",
                    "isa_tag": "data_file",
                    "required": True,
                },
                {"name": "protocol", "type": "string", "isa_tag": "protocol"},
            ],
            "seek": {"role": "Sample", "template": "CropXR combined data file"},
        }
        assay["fields"].append(
            {"name": "combined", "type": "list", "items": "Combined"}
        )
    return spec


def _dataset(*, assays: tuple[str, ...], combined: bool = False) -> MetaseedClient:
    c = MetaseedClient.from_spec(_spec(combined=combined))
    inv = c.create_entity(
        "Investigation", {"identifier": "I1", "title": "inv"}, skip_validation=True
    )
    study = c.create_entity(
        "Study",
        {"study_id": "S1", "title": "study"},
        parent_id=inv.id,
        skip_validation=True,
    )
    c.create_entity(
        "Source", {"Source Name": "SRC-1"}, parent_id=study.id, skip_validation=True
    )
    c.create_entity(
        "Unit",
        {"Input": "SRC-1", "subject_id": "OU-1"},
        parent_id=study.id,
        skip_validation=True,
    )
    for n in assays:
        a = c.create_entity(
            "Assay",
            {
                "identifier": n,
                "title": f"assay {n}",
                "trait": "height",
                "assay_class": "MODEL",
                "assay_type": _TYPE_URI,
            },
            parent_id=study.id,
            skip_validation=True,
        )
        c.create_entity(
            "Material",
            {"Input": "OU-1", "experiment_id": f"EXP-{n}"},
            parent_id=a.id,
            skip_validation=True,
        )
        c.create_entity(
            "File",
            {"Input": f"EXP-{n}", "file_name": f"{n}.csv"},
            parent_id=a.id,
            skip_validation=True,
        )
        if combined:
            c.create_entity(
                "Combined",
                {"Input": "OU-1", "file_name": f"{n}.zip"},
                parent_id=a.id,
                skip_validation=True,
            )
    return c


def _seek() -> _FakeSeek:
    seek = _FakeSeek()
    seek.emt_ids = {"CropXR phenotyping assay": "22"}
    seek.emt_attributes = {"22": {"trait": (None, "String")}}
    return seek


def _re_push(
    c: MetaseedClient, *missing: str
) -> tuple[dict[str, dict[str, Any]], _FakeSeek]:
    """Push ``c``, then push it again to an instance lacking the ``missing`` titles.

    Returns the first push's assays and streams by title, and the second
    instance, whose calls are what the re-push created.
    """
    first = _seek()
    result = sync_dataset_to_seek(first, c, project_id="1", sharing="download")
    assert not result.errors, result.errors
    held = {p["title"]: p for kind, p in first.calls if kind in ("assay", "stream")}
    second = _holding(first, result)
    second.emt_ids, second.emt_attributes = first.emt_ids, first.emt_attributes
    for title in missing:
        del second.existing_assays[(title, held[title]["study_id"])]
    again = sync_dataset_to_seek(second, c, project_id="1", sharing="download")
    assert not again.errors, again.errors
    return held, second


class TestAMemberMissingOnARePushIsCreatedAsPlanned:
    def test_it_gets_the_record_s_class_type_and_extended_metadata(self) -> None:
        held, second = _re_push(_dataset(assays=("one", "two")), _MEMBER)

        (made,) = _of_kind(second, "assay")
        assert made["title"] == _MEMBER
        for key in ("assay_class_id", "assay_type_uri", "extended_metadata"):
            assert made[key] == held[_MEMBER][key], key
        assert made["extended_metadata"] == ("22", {"trait": "height"})

    def test_it_goes_in_the_stream_its_chain_was_placed_in(self) -> None:
        # Assay one took the Study's stream; assay two has its own. Put in
        # the Study's, the recreated member would be spliced into assay one.
        held, second = _re_push(_dataset(assays=("one", "two")), _MEMBER)

        (made,) = _of_kind(second, "assay")
        assert made["assay_stream_id"] == held["assay two - stream"]["id"]
        assert not _of_kind(second, "stream")

    def test_a_member_of_the_first_chain_goes_in_the_study_s_stream(self) -> None:
        member = "assay one (CropXR phenotyping data file)"
        held, second = _re_push(_dataset(assays=("one",)), member)

        (made,) = _of_kind(second, "assay")
        assert made["assay_stream_id"] == held["study - stream"]["id"]

    def test_a_later_chain_goes_in_its_own_stream(self) -> None:
        member = "assay one (CropXR combined data file)"
        held, second = _re_push(_dataset(assays=("one",), combined=True), member)

        (made,) = _of_kind(second, "assay")
        assert made["assay_stream_id"] == held["assay one - Combined stream"]["id"]
        assert not _of_kind(second, "stream")

    def test_a_later_chain_whose_stream_is_missing_gets_it_back(self) -> None:
        member = "assay one (CropXR combined data file)"
        stream = "assay one - Combined stream"
        _, second = _re_push(_dataset(assays=("one",), combined=True), member, stream)

        (made,) = _of_kind(second, "assay")
        (recreated,) = _of_kind(second, "stream")
        assert recreated["title"] == stream
        assert recreated["sharing"] == "download"
        assert made["assay_stream_id"] == recreated["id"]


class TestEveryStreamTakesThePushSharingLevel:
    def test_the_study_s_stream_and_an_assay_s_own_stream(self) -> None:
        seek = _seek()
        sync_dataset_to_seek(
            seek, _dataset(assays=("one", "two")), project_id="1", sharing="download"
        )
        streams = {s["title"]: s["sharing"] for s in _of_kind(seek, "stream")}
        assert streams == {
            "study - stream": "download",
            "assay two - stream": "download",
        }

    def test_a_later_chain_s_stream(self) -> None:
        seek = _seek()
        sync_dataset_to_seek(
            seek,
            _dataset(assays=("one",), combined=True),
            project_id="1",
            sharing="download",
        )
        streams = {s["title"]: s["sharing"] for s in _of_kind(seek, "stream")}
        assert streams["assay one - Combined stream"] == "download"

    def test_a_profile_declared_stream(self) -> None:
        seek = _FakeSeek()
        sync_dataset_to_seek(
            seek, _profile_stream_dataset(), project_id="1", sharing="download"
        )
        (analysis,) = [s for s in _of_kind(seek, "stream") if s["title"] == "analysis"]
        assert analysis["sharing"] == "download"


_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed" / "seek"


def _calls_create_isa_assay(node: ast.AST) -> bool:
    """Whether ``node`` is a call to a client's ``create_isa_assay``."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "create_isa_assay"
        and not (isinstance(node.func.value, ast.Name) and node.func.value.id == "self")
    )


def _create_isa_assay_callers() -> list[str]:
    """``module.function`` of every call to ``create_isa_assay`` in the plugin."""
    return [
        f"{path.stem}.{func.name}"
        for path in sorted(_SRC.rglob("*.py"))
        for func in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(func, ast.FunctionDef)
        for node in ast.walk(func)
        if _calls_create_isa_assay(node)
    ]


def test_one_function_creates_assays_and_one_creates_streams() -> None:
    # A second creating call is how both findings arose: a reuse path that
    # created Assays its own way, and three stream sites that each forgot
    # the sharing level.
    assert sorted(_create_isa_assay_callers()) == [
        "placement._create_assay",
        "streams.create_stream",
    ]
