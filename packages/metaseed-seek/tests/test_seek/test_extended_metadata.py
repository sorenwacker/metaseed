"""Study and Assay field values are pushed into the installed Extended Metadata Types.

An entity names its type by title (``seek.extended_metadata``); a prefix group
(``seek.extended_metadata_groups``) sends flattened ``site_*`` fields into the
nested ``location`` type. See ``docs/architecture/seek-isa-compliance.md``.
"""

from __future__ import annotations

import copy
from typing import Any

from metaseed import MetaseedClient
from metaseed.seek.payloads import extended_metadata_pairs, isa_study_form
from metaseed.seek.sync import sync_dataset_to_seek

from .test_sync import _FakeSeek, _of_kind
from .test_template_bound import _SPEC


def _spec_with_metadata() -> dict[str, Any]:
    spec = copy.deepcopy(_SPEC)
    study = spec["entities"]["Study"]
    study["fields"] = [
        *study["fields"][:2],
        {"name": "study_start_date", "type": "string"},
        {"name": "site_latitude", "type": "string"},
        {"name": "site_country", "type": "string"},
        {"name": "not_in_seek", "type": "string"},
        *study["fields"][2:],
    ]
    study["seek"] = {
        "role": "Study",
        "extended_metadata": "CropXR phenotyping study",
        "extended_metadata_groups": {"site": "location"},
    }
    spec["entities"]["Assay"]["fields"].insert(
        3, {"name": "instrument_metadata", "type": "uri"}
    )
    spec["entities"]["Assay"]["seek"] = {
        "role": "Assay",
        "extended_metadata": "CropXR phenotyping assay",
    }
    return spec


def _seek() -> _FakeSeek:
    seek = _FakeSeek()
    seek.emt_ids = {"CropXR phenotyping study": "19", "CropXR phenotyping assay": "22"}
    seek.emt_attributes = {
        "19": {
            "study_id": (None, "String"),
            "study_start_date": (None, "String"),
            "location": ("18", "Linked Extended Metadata"),
        },
        "18": {
            "latitude": (None, "String"),
            "country": (None, "Controlled Vocabulary"),
        },
        "22": {
            "trait": (None, "String"),
            "instrument_metadata": (None, "Registered Data file"),
        },
    }
    return seek


def _dataset() -> MetaseedClient:
    c = MetaseedClient.from_spec(_spec_with_metadata())
    inv = c.create_entity(
        "Investigation", {"identifier": "I1", "title": "inv"}, skip_validation=True
    )
    study = c.create_entity(
        "Study",
        {
            "study_id": "S1",
            "title": "study",
            "study_start_date": "2026-03-01",
            "site_latitude": "51.98",
            "site_country": "Netherlands",
            "not_in_seek": "x",
        },
        parent_id=inv.id,
        skip_validation=True,
    )
    c.create_entity(
        "Assay",
        {
            "identifier": "A1",
            "title": "assay one",
            "trait": "height",
            "instrument_metadata": "https://example.org/camera.json",
        },
        parent_id=study.id,
        skip_validation=True,
    )
    return c


def test_a_value_of_any_type_is_sent_as_the_text_seek_reads() -> None:
    # A FAIR Data Station type's attributes are Strings, which store the text as
    # sent; a boolean was sent as Python's "True" where SEEK's Boolean reads
    # "true" (#594).
    root = "isa_study[study][extended_metadata_attributes][data]"
    pairs = dict(
        extended_metadata_pairs(
            "isa_study[study]",
            "19",
            {
                "irrigated": True,
                "covered": False,
                "plot_count": 12,
                "mean_height": 1.5,
            },
        )
    )
    assert pairs[f"{root}[irrigated]"] == "true"
    assert pairs[f"{root}[covered]"] == "false"
    assert pairs[f"{root}[plot_count]"] == "12"
    assert pairs[f"{root}[mean_height]"] == "1.5"
    flags = [
        v
        for k, v in extended_metadata_pairs("p", "1", {"flags": [True, False]})
        if k.endswith("[flags][]")
    ]
    assert flags == ["true", "false"]


def test_the_form_pairs_follow_seeks_permitted_keys() -> None:
    pairs = extended_metadata_pairs(
        "isa_study[study]",
        "19",
        {
            "study_id": "S1",
            "location": {"latitude": "51.98"},
            "tags": ["a", "b"],
            "empty": "",
        },
    )
    assert pairs == [
        (
            "isa_study[study][extended_metadata_attributes][extended_metadata_type_id]",
            "19",
        ),
        ("isa_study[study][extended_metadata_attributes][data][study_id]", "S1"),
        (
            "isa_study[study][extended_metadata_attributes][data][location][latitude]",
            "51.98",
        ),
        ("isa_study[study][extended_metadata_attributes][data][tags][]", "a"),
        ("isa_study[study][extended_metadata_attributes][data][tags][]", "b"),
    ]


def test_the_study_form_carries_the_metadata() -> None:
    pairs = isa_study_form(
        title="s",
        investigation_id="1",
        source_title="src",
        source_attributes=[],
        collection_title="col",
        collection_attributes=[],
        extended_metadata=("19", {"study_id": "S1"}),
    )
    assert (
        "isa_study[study][extended_metadata_attributes][data][study_id]",
        "S1",
    ) in pairs


def test_study_values_land_in_the_type_with_the_nested_group() -> None:
    seek = _seek()
    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")
    assert not result.errors, result.errors
    (study,) = _of_kind(seek, "study")
    type_id, data = study["extended_metadata"]
    assert type_id == "19"
    assert data == {
        "study_id": "S1",
        "study_start_date": "2026-03-01",
        "location": {"latitude": "51.98", "country": "Netherlands"},
    }


def test_grouped_fields_fall_back_to_flat_when_the_type_has_no_nested_group() -> None:
    """SEEK's FAIR-DS TTL import builds only flat Extended Metadata Types, so a
    type set up that way carries ``site_latitude``/``site_country`` directly, not
    a nested ``location``. The sync must place the grouped fields flat there
    rather than reporting them missing (the "no attribute for site_*" failure)."""
    seek = _seek()
    # A flat type, as the model-TTL upload produces: no nested "location", the
    # grouped fields present under their full names.
    seek.emt_attributes["19"] = {
        "study_id": (None, "String"),
        "study_start_date": (None, "String"),
        "site_latitude": (None, "String"),
        "site_country": (None, "String"),
    }
    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")
    assert not result.errors, result.errors
    (study,) = _of_kind(seek, "study")
    _type_id, data = study["extended_metadata"]
    assert data.get("site_latitude") == "51.98"
    assert data.get("site_country") == "Netherlands"
    assert "location" not in data
    assert not any("site_" in msg for _, msg in result.notes), result.notes


def test_a_field_the_type_lacks_is_reported_not_dropped_silently() -> None:
    seek = _seek()
    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")
    assert any("not_in_seek" in msg for _, msg in result.notes), result.notes
    # The record's own identity fields are its title, not metadata beside it.
    assert not any("identifier" in msg or "title" in msg for _, msg in result.notes)
    # A note, not a skipped entity: the Study itself reached SEEK.
    assert not result.skipped


def test_assay_values_land_in_the_assay_type() -> None:
    seek = _seek()
    sync_dataset_to_seek(seek, _dataset(), project_id="1")
    (assay,) = _of_kind(seek, "assay")
    type_id, data = assay["extended_metadata"]
    assert type_id == "22"
    assert data["trait"] == "height"


def test_a_registered_data_file_attribute_is_registered_and_sent_as_its_id() -> None:
    # "Registered Data file" holds a SEEK DataFile reference; the URL is
    # registered as a remote data file and the attribute receives its id.
    seek = _seek()
    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")
    assert not result.errors
    (file,) = _of_kind(seek, "data_file")
    assert file["url"] == "https://example.org/camera.json"
    (assay,) = _of_kind(seek, "assay")
    assert assay["extended_metadata"][1]["instrument_metadata"] == next(
        iter(result.data_files.values())
    )


def test_a_reference_typed_attribute_that_is_not_a_file_is_reported_not_sent() -> None:
    seek = _seek()
    seek.emt_attributes["22"]["operator"] = (None, "Registered Sample")
    spec = _spec_with_metadata()
    spec["entities"]["Assay"]["fields"].append({"name": "operator", "type": "string"})
    c = MetaseedClient.from_spec(spec)
    inv = c.create_entity("Investigation", {"identifier": "I1"}, skip_validation=True)
    study = c.create_entity(
        "Study",
        {"study_id": "S1", "title": "Study S1"},
        parent_id=inv.id,
        skip_validation=True,
    )
    c.create_entity(
        "Assay",
        {"identifier": "A1", "trait": "h", "operator": "Sam"},
        parent_id=study.id,
        skip_validation=True,
    )
    result = sync_dataset_to_seek(seek, c, project_id="1")
    assert not result.errors
    assert any("operator" in msg and "reference" in msg for _, msg in result.notes), (
        result.notes
    )
    assert not result.skipped


def test_a_missing_type_is_an_error_not_a_silent_drop() -> None:
    seek = _FakeSeek()  # no types installed
    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")
    assert any("CropXR phenotyping study" in msg for _, msg in result.errors)


def test_of_two_assay_types_of_one_title_the_one_matching_the_profile_is_filled() -> (
    None
):
    """SEEK keeps several types of one title; the index lists the newest last,
    and the sync used to fill whichever came last (#527)."""
    seek = _seek()
    seek.emt_ids["CropXR phenotyping assay"] = "25"
    seek.emt_details = [
        {
            "id": "22",
            "title": "CropXR phenotyping assay",
            "supported_type": "Assay",
            "attributes": [
                {
                    "title": "trait",
                    "type": "String",
                    "vocabulary_id": None,
                    "linked_id": None,
                },
                {
                    "title": "instrument_metadata",
                    "type": "Web link",
                    "vocabulary_id": None,
                    "linked_id": None,
                },
            ],
        },
        {
            "id": "25",
            "title": "CropXR phenotyping assay",
            "supported_type": "Assay",
            "attributes": [
                {
                    "title": "trait",
                    "type": "Text",
                    "vocabulary_id": None,
                    "linked_id": None,
                },
            ],
        },
    ]

    sync_dataset_to_seek(seek, _dataset(), project_id="1")

    (assay,) = _of_kind(seek, "assay")
    assert assay["extended_metadata"][0] == "22"


def test_without_the_profile_s_own_types_the_fair_data_station_types_are_filled() -> (
    None
):
    """The FAIR Data Station route leaves SEEK's titles and a flat model (#529):
    the Study type carries the grouped fields under their full names."""
    seek = _FakeSeek()
    seek.emt_ids = {
        "FDS Study - cropxr-mini 1.0": "51",
        "FDS Assay - cropxr-mini 1.0": "52",
    }
    seek.emt_attributes = {
        "51": {
            "study_id": (None, "String"),
            "site_latitude": (None, "String"),
            "site_country": (None, "String"),
        },
        "52": {"trait": (None, "String")},
    }

    result = sync_dataset_to_seek(seek, _dataset(), project_id="1")

    assert not result.errors, result.errors
    (study,) = _of_kind(seek, "study")
    (assay,) = _of_kind(seek, "assay")
    assert study["extended_metadata"] == (
        "51",
        {"study_id": "S1", "site_latitude": "51.98", "site_country": "Netherlands"},
    )
    assert assay["extended_metadata"] == ("52", {"trait": "height"})


def test_a_fair_data_station_type_titled_for_another_profile_is_filled() -> None:
    """SEEK creates no type from a .ttl whose types match installed ones by their
    attribute PIDs; it reuses those, titled for another profile or version, and
    the sync fills the one with the profile's PIDs whatever its title (#607)."""
    from metaseed.seek.naming import property_iris

    study_fields = [
        "study_id",
        "study_start_date",
        "site_latitude",
        "site_country",
        "not_in_seek",
    ]
    seek = _FakeSeek()
    seek.emt_ids = {"FDS Study - another-profile 2.0": "89"}
    seek.emt_details = [
        {
            "id": "89",
            "title": "FDS Study - another-profile 2.0",
            "supported_type": "Study",
            "enabled": True,
            "attributes": [
                {
                    "title": name,
                    "type": "String",
                    "vocabulary_id": None,
                    "linked_id": None,
                    "pid": property_iris(_dataset().profile_spec)[name],
                }
                for name in study_fields
            ],
        }
    ]
    seek.emt_attributes = {"89": dict.fromkeys(study_fields, (None, "String"))}

    sync_dataset_to_seek(seek, _dataset(), project_id="1")

    (study,) = _of_kind(seek, "study")
    assert study["extended_metadata"] == (
        "89",
        {
            "study_id": "S1",
            "study_start_date": "2026-03-01",
            "site_latitude": "51.98",
            "site_country": "Netherlands",
            "not_in_seek": "x",
        },
    )


def test_with_no_type_matching_the_profile_the_one_of_the_title_is_filled() -> None:
    seek = _seek()
    seek.emt_details = [
        {
            "id": "22",
            "title": "CropXR phenotyping assay",
            "supported_type": "Assay",
            "attributes": [
                {
                    "title": "trait",
                    "type": "Text",
                    "vocabulary_id": None,
                    "linked_id": None,
                },
            ],
        },
    ]

    sync_dataset_to_seek(seek, _dataset(), project_id="1")

    (assay,) = _of_kind(seek, "assay")
    assert assay["extended_metadata"][0] == "22"
