"""A Study's experimentalists and an Assay's tags are SEEK record fields (#525).

SEEK's API takes them on the record (``studyPost``, ``assayPost``), so they are
no attribute of an Extended Metadata Type. metaseed put both into the types,
which the CropXR types deployed on SEEK do not have, and sent only the title
of a Study or Assay, so their descriptions never reached SEEK either. See
docs/guides/seek-export.md, *Install the Extended Metadata Types*.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from metaseed import MetaseedClient
from metaseed.seek.client import SeekClient
from metaseed.seek.model_export import type_definitions
from metaseed.seek.payloads import isa_assay_form, isa_study_form
from metaseed.seek.sync import sync_dataset_to_seek
from metaseed.specs.builder import SpecBuilder

from .test_extended_metadata import _seek, _spec_with_metadata
from .test_sync import _of_kind


def _spec() -> dict[str, Any]:
    spec = _spec_with_metadata()
    spec["entities"]["Study"]["fields"].insert(
        2, {"name": "experimentalists", "type": "string"}
    )
    spec["entities"]["Study"]["fields"].insert(
        2, {"name": "description", "type": "string"}
    )
    assay = spec["entities"]["Assay"]["fields"]
    assay.insert(2, {"name": "tags", "type": "list", "items": "string"})
    assay.insert(2, {"name": "description", "type": "string"})
    return spec


def _dataset() -> MetaseedClient:
    c = MetaseedClient.from_spec(_spec())
    inv = c.create_entity(
        "Investigation", {"identifier": "I1", "title": "inv"}, skip_validation=True
    )
    study = c.create_entity(
        "Study",
        {
            "study_id": "S1",
            "title": "study",
            "description": "A drought trial.",
            "experimentalists": "A. Researcher",
            "study_start_date": "2026-03-01",
        },
        parent_id=inv.id,
        skip_validation=True,
    )
    c.create_entity(
        "Assay",
        {
            "identifier": "A1",
            "title": "assay one",
            "description": "Leaf height.",
            "tags": ["drought", "height"],
            "trait": "height",
        },
        parent_id=study.id,
        skip_validation=True,
    )
    return c


def test_the_types_hold_no_record_field() -> None:
    spec = SpecBuilder.from_yaml(json.dumps(_spec())).spec

    titles = {
        d.title: {a["title"] for a in d.attributes} for d in type_definitions(spec)
    }

    assert "experimentalists" not in titles["CropXR phenotyping study"]
    assert "description" not in titles["CropXR phenotyping study"]
    assert "tags" not in titles["CropXR phenotyping assay"]
    assert "description" not in titles["CropXR phenotyping assay"]


def test_the_sync_puts_the_record_fields_on_the_record() -> None:
    seek = _seek()

    sync_dataset_to_seek(seek, _dataset(), project_id="1")

    study = _of_kind(seek, "study")[0]
    assert study["description"] == "A drought trial."
    assert study["experimentalists"] == "A. Researcher"
    assert "experimentalists" not in study["extended_metadata"][1]
    assay = next(a for a in _of_kind(seek, "assay") if a["title"] == "assay one")
    assert assay["description"] == "Leaf height."
    assert "tags" not in assay["extended_metadata"][1]
    tagged = _of_kind(seek, "assay_tags")
    assert tagged == [{"assay_id": assay["id"], "tags": ["drought", "height"]}]


def test_the_isa_forms_carry_the_record_fields() -> None:
    study = isa_study_form(
        title="s",
        investigation_id="1",
        source_title="src",
        source_attributes=[],
        collection_title="col",
        collection_attributes=[],
        description="A drought trial.",
        experimentalists="A. Researcher",
    )
    assay = isa_assay_form(
        title="a", study_id="2", assay_class_id=1, description="Leaf height."
    )

    assert ("isa_study[study][description]", "A drought trial.") in study
    assert ("isa_study[study][experimentalists]", "A. Researcher") in study
    assert ("isa_assay[assay][description]", "Leaf height.") in assay


def test_the_client_sets_an_assays_tags_through_the_api() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": {"id": "7", "type": "assays"}})

    client = SeekClient(
        "http://seek.test",
        token="k",  # noqa: S106 — a fake for the mock transport, not a secret
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    client.set_assay_tags("7", ["drought", "height"])

    assert seen[0].method == "PATCH"
    assert seen[0].url.path == "/assays/7"
    body = json.loads(seen[0].content)
    assert body["data"]["attributes"] == {"tags": ["drought", "height"]}
