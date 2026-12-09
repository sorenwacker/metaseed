"""An Assay record whose ``assay_class`` is STREAM becomes an assay stream (#498).

SEEK builds no Sample Type for a stream (``ISAAssay.new``), and its controller
then sets the contributor of that missing type when the form carries Sample
Type fields: a 500. The sync sent such a record through the ordinary assay
path, Sample Type and all, and placed the Assays under it in the Study's
stream. See docs/guides/seek-ready-profiles.md (the ``assay_class`` paragraph).
"""

from __future__ import annotations

from typing import Any

from tests.test_seek.test_sync import _FakeSeek

from metaseed import MetaseedClient
from metaseed.seek.payloads import ASSAY_CLASS_IDS
from metaseed.seek.sync import sync_dataset_to_seek


def _field(name: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "type": "string", **extra}


_SPEC: dict[str, Any] = {
    "name": "test-streams",
    "version": "1.0",
    "root_entity": "Investigation",
    "entities": {
        "Investigation": {
            "fields": [
                _field("title"),
                {"name": "studies", "type": "list", "items": "Study"},
            ],
            "seek": {"role": "Investigation"},
        },
        "Study": {
            "fields": [
                _field("title"),
                {"name": "analyses", "type": "list", "items": "Analysis"},
            ],
            "seek": {"role": "Study"},
        },
        "Analysis": {
            "fields": [
                _field("title"),
                _field("assay_class"),
                {"name": "steps", "type": "list", "items": "Step"},
                {"name": "results", "type": "list", "items": "Result"},
            ],
            "seek": {"role": "Assay"},
        },
        "Step": {
            "fields": [_field("title"), _field("assay_class")],
            "seek": {"role": "Assay"},
        },
        "Result": {
            "fields": [_field("title")],
            "seek": {"role": "Sample"},
        },
    },
}


def _dataset(*, with_result: bool = False) -> MetaseedClient:
    c = MetaseedClient.from_spec(_SPEC)
    inv = c.create_entity("Investigation", {"title": "inv"}, skip_validation=True)
    study = c.create_entity(
        "Study", {"title": "study"}, parent_id=inv.id, skip_validation=True
    )
    analysis = c.create_entity(
        "Analysis",
        {"title": "analysis", "assay_class": "STREAM"},
        parent_id=study.id,
        skip_validation=True,
    )
    for name in ("trimming", "alignment"):
        c.create_entity(
            "Step",
            {"title": name, "assay_class": "MODEL"},
            parent_id=analysis.id,
            skip_validation=True,
        )
    if with_result:
        c.create_entity(
            "Result", {"title": "counts"}, parent_id=analysis.id, skip_validation=True
        )
    return c


def _assays(seek: _FakeSeek) -> dict[str, dict[str, Any]]:
    return {p["title"]: p for kind, p in seek.calls if kind in ("stream", "assay")}


def test_a_stream_record_is_created_as_a_stream_without_a_sample_type() -> None:
    seek = _FakeSeek()

    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")

    streams = [p for kind, p in seek.calls if kind == "stream"]
    analysis = [p for p in streams if p["title"] == "analysis"]
    assert analysis, (
        f"'analysis' was not created as a stream: {_assays(seek)['analysis']}"
    )
    assert analysis[0]["assay_class_id"] == ASSAY_CLASS_IDS["STREAM"]
    assert not result.errors, result.errors


def test_the_assays_under_it_are_placed_in_that_stream() -> None:
    seek = _FakeSeek()
    client = _dataset()

    result = sync_dataset_to_seek(seek, client, project_id="1")

    stream_id = result.assays[_node_id(client, "Analysis")]
    by_title = _assays(seek)
    assert by_title["trimming"]["assay_stream_id"] == stream_id
    assert by_title["alignment"]["assay_stream_id"] == stream_id


def test_a_sample_nested_directly_under_a_stream_is_skipped() -> None:
    seek = _FakeSeek()

    result = sync_dataset_to_seek(seek, _dataset(with_result=True), project_id="1")

    skipped = " ".join(reason for _, reason in result.skipped)
    assert "Result" in skipped and "stream" in skipped, result.skipped
    assert not [p for kind, p in seek.calls if kind == "sample"]


def _node_id(client: MetaseedClient, entity_type: str) -> str:
    stack = list(client.get_tree())
    while stack:
        node = stack.pop()
        if node.entity_type == entity_type:
            return str(node.id)
        stack.extend(node.children)
    raise AssertionError(f"no {entity_type} in the dataset")


def test_the_study_gets_no_empty_stream_of_its_own() -> None:
    # SEEK's ISA exporter reads the samples of every stream's first assay, so
    # an empty stream fails the export (verified on the test SEEK 261209).
    seek = _FakeSeek()

    sync_dataset_to_seek(seek, _dataset(), project_id="1")

    streams = [p["title"] for kind, p in seek.calls if kind == "stream"]
    assert streams == ["analysis"], streams


def test_a_study_without_assays_gets_no_stream() -> None:
    c = MetaseedClient.from_spec(_SPEC)
    inv = c.create_entity("Investigation", {"title": "inv"}, skip_validation=True)
    c.create_entity("Study", {"title": "study"}, parent_id=inv.id, skip_validation=True)
    seek = _FakeSeek()

    sync_dataset_to_seek(seek, c, project_id="1")

    assert not [p for kind, p in seek.calls if kind == "stream"]
