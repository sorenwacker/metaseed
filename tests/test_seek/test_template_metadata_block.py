"""A template's metadata block: its group and its assay types (#521, gaps 3 and 4).

The group was always the profile name and the measurement and technology types
were never written, so an exported template differed from the one an instance
was set up with (``CropXR-1.3.0``, ``genome sequencing``). See
docs/guides/seek-export.md, *Profiles for an instance whose templates are
already installed*.
"""

from __future__ import annotations

import copy
from typing import Any

from tests.test_seek.test_template_bound import _SPEC

from metaseed import MetaseedClient
from metaseed.seek.definitions import apply_isa_templates
from metaseed.seek.templates import to_isa_template_json
from metaseed.specs.linkml import from_linkml, to_linkml
from metaseed.specs.versioning import SUPPORTED_SPEC_VERSION


def _spec(**profile_seek: Any) -> dict[str, Any]:
    spec = copy.deepcopy(_SPEC)
    spec["version"] = "1.3.0"
    if profile_seek:
        spec["seek"] = profile_seek
    spec["entities"]["Material"]["seek"].update(
        measurement_type="genome sequencing", technology_type="nucleotide sequencing"
    )
    return spec


def _templates(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    profile = MetaseedClient.from_spec(spec).facade.profile_spec
    return {
        t["metadata"]["name"]: t["metadata"]
        for t in to_isa_template_json(profile)["data"]
    }


def test_a_template_group_is_the_group_name_and_the_profile_version() -> None:
    metadata = _templates(_spec(template_group="CropXR"))

    assert {m["group"] for m in metadata.values()} == {"CropXR-1.3.0"}


def test_without_a_template_group_the_group_is_the_profile_name() -> None:
    metadata = _templates(_spec())

    assert {m["group"] for m in metadata.values()} == {"cropxr-mini"}


def test_an_assay_entity_s_types_are_written_on_its_template() -> None:
    metadata = _templates(_spec())

    assay = metadata["CropXR phenotyping assay"]
    assert assay["isa_measurement_type"] == "genome sequencing"
    assert assay["isa_technology_type"] == "nucleotide sequencing"
    assert "isa_measurement_type" not in metadata["CropXR source"]


def test_both_settings_survive_the_linkml_round_trip() -> None:
    profile = MetaseedClient.from_spec(
        _spec(template_group="CropXR")
    ).facade.profile_spec

    back = from_linkml(to_linkml(profile))

    assert back.seek is not None and back.seek.template_group == "CropXR"
    material = back.entities["Material"].seek
    assert material is not None
    assert (material.measurement_type, material.technology_type) == (
        "genome sequencing",
        "nucleotide sequencing",
    )


def test_import_templates_reads_the_assay_types_back() -> None:
    profile = MetaseedClient.from_spec(_spec()).facade.profile_spec
    templates = to_isa_template_json(profile)["data"]
    document = copy.deepcopy(_SPEC)

    apply_isa_templates(document, templates)

    assert (
        document["entities"]["Material"]["seek"]["measurement_type"]
        == "genome sequencing"
    )
    assert (
        document["entities"]["Material"]["seek"]["technology_type"]
        == "nucleotide sequencing"
    )


def test_the_new_settings_are_a_declared_format_version() -> None:
    # An older metaseed must name the format version a profile using them needs.
    assert tuple(int(p) for p in SUPPORTED_SPEC_VERSION.split(".")) >= (0, 9)
