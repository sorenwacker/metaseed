"""On a real SEEK, the model TTL yields the Extended Metadata Types it describes.

Marked ``network`` and skipped by the default run; set ``SEEK_URL`` and
``SEEK_API_KEY`` (an administrator's token) as for ``test_live.py``. Each test
posts the file to *Extended Metadata Types -> create from FAIR Data Station
TTL*, which only previews the types it would create; nothing is saved, since
creating them takes a second submit.
"""

from __future__ import annotations

import html
import json
import os
import re
from typing import Any

import pytest

from metaseed.seek.fairds import to_fair_data_station_model_rdf
from metaseed.specs.loader import SpecLoader
from metaseed.specs.schema import (
    EntityDefSpec,
    FieldSpec,
    FieldType,
    ProfileSpec,
    SeekEntityConfig,
)

pytestmark = pytest.mark.network


def _preview(turtle: str) -> list[dict[str, Any]]:
    """The type documents SEEK's TTL preview would create."""
    from metaseed.seek import SeekClient

    url, token = os.environ.get("SEEK_URL"), os.environ.get("SEEK_API_KEY")
    if not url or not token:
        pytest.skip("set SEEK_URL and SEEK_API_KEY (an administrator's token)")
    # SEEK answers the preview after running SPARQL over the file: slow.
    seek = SeekClient(url, token=token, timeout=600)
    response = seek._send(
        "POST",
        "/extended_metadata_types/create_from_fair_ds_ttl",
        headers={"Accept": "text/html"},
        files={"emt_fair_ds_ttl_file": ("model.ttl", turtle.encode(), "text/turtle")},
    )
    assert response.status_code == 200, response.status_code
    return [
        json.loads(html.unescape(value))
        for value in re.findall(
            r'name="emt_jsons\[\]"[^>]*value="([^"]*)"', response.text
        )
    ]


def test_a_small_model_file_yields_its_types() -> None:
    # 5.5 KB before padding: SEEK read it as empty and created nothing.
    profile = SpecLoader().load_profile("5.0", "seek-ready-template")

    types = _preview(to_fair_data_station_model_rdf(profile))

    assert "FDS Assay - seek-ready-template 5.0" in [t["title"] for t in types]


def test_two_assay_entities_share_one_type_with_both_their_fields() -> None:
    # The cropxr-data-analysis shape: Analysis and AnalysisStep are both
    # Assays; SEEK builds one Assay type, which must hold both entities' fields.
    profile = ProfileSpec(
        name="test-two-assays",
        version="1.0",
        root_entity="Investigation",
        entities={
            "Investigation": EntityDefSpec(
                seek=SeekEntityConfig(role="Investigation"),
                fields=[
                    FieldSpec(name="title", type=FieldType.STRING),
                    FieldSpec(name="studies", type=FieldType.LIST, items="Study"),
                ],
            ),
            "Study": EntityDefSpec(
                seek=SeekEntityConfig(role="Study"),
                fields=[
                    FieldSpec(name="title", type=FieldType.STRING),
                    FieldSpec(name="analyses", type=FieldType.LIST, items="Analysis"),
                ],
            ),
            "Analysis": EntityDefSpec(
                seek=SeekEntityConfig(role="Assay"),
                fields=[
                    FieldSpec(name="title", type=FieldType.STRING),
                    FieldSpec(name="test_pipeline", type=FieldType.STRING),
                    FieldSpec(name="steps", type=FieldType.LIST, items="AnalysisStep"),
                ],
            ),
            "AnalysisStep": EntityDefSpec(
                seek=SeekEntityConfig(role="Assay"),
                fields=[
                    FieldSpec(name="title", type=FieldType.STRING),
                    FieldSpec(name="test_tool", type=FieldType.STRING),
                ],
            ),
        },
    )

    types = _preview(to_fair_data_station_model_rdf(profile))

    (assay,) = [t for t in types if t["supported_type"] == "Assay"]
    assert assay["title"] == "FDS Assay - test-two-assays 1.0"
    attributes = {a["title"] for a in assay["attributes"]}
    assert {"test_pipeline", "test_tool"} <= attributes, attributes
