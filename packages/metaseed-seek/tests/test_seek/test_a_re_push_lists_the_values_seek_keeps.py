"""A re-push lists the values a reused record holds otherwise on SEEK.

A second push reuses the Investigation, Study and Assay an earlier push made,
found by title, and does not change them. A description or Extended Metadata
value edited in the dataset since then stayed behind on SEEK without a word;
each now appears under *Values not sent* with both values.
"""

from __future__ import annotations

from typing import Any

from metaseed import MetaseedClient
from metaseed.seek.sync import sync_dataset_to_seek

from .test_extended_metadata import _seek, _spec_with_metadata
from .test_sync import _FakeSeek


def _dataset(description: str = "Two cultivars.") -> MetaseedClient:
    """An Investigation with a description over a Study and an Assay that carry
    Extended Metadata: nested site fields and a Registered Data file value."""
    spec = _spec_with_metadata()
    spec["entities"]["Investigation"]["fields"].insert(
        2, {"name": "description", "type": "string", "example": "A trial."}
    )
    c = MetaseedClient.from_spec(spec)
    inv = c.create_entity(
        "Investigation",
        {"identifier": "I1", "title": "inv", "description": description},
        skip_validation=True,
    )
    study = c.create_entity(
        "Study",
        {
            "study_id": "S1",
            "title": "study",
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


def _held_after(first: _FakeSeek) -> _FakeSeek:
    """A SEEK on which ``first``'s push left its records, Extended Metadata types
    and all, read back the way SEEK's JSON:API gives them."""
    second = _FakeSeek(
        _n=first._n, emt_ids=first.emt_ids, emt_attributes=first.emt_attributes
    )
    tags = {p["assay_id"]: p["tags"] for kind, p in first.calls if kind == "assay_tags"}
    for kind, payload in first.calls:
        if kind == "investigation":
            second.existing_investigations[payload["title"]] = payload["id"]
            second.held[("investigations", payload["id"])] = {
                "title": payload["title"],
                "description": payload["description"],
            }
        elif kind == "study":
            second.existing_studies[(payload["title"], payload["investigation_id"])] = (
                payload["id"]
            )
            second.held[("studies", payload["id"])] = _as_seek_returns(payload)
        elif kind in ("assay", "stream"):
            second.existing_assays[(payload["title"], payload["study_id"])] = payload[
                "id"
            ]
            second.held[("assays", payload["id"])] = {
                **_as_seek_returns(payload),
                "tags": tags.get(payload["id"], []),
            }
    second.study_types = dict(first.study_types)
    second.assay_types = dict(first.assay_types)
    second.input_links = dict(first.input_links)
    return second


def _as_seek_returns(payload: dict[str, Any]) -> dict[str, Any]:
    metadata = payload.get("extended_metadata")
    return {
        "title": payload["title"],
        "description": payload.get("description"),
        "experimentalists": payload.get("experimentalists"),
        "extended_attributes": (
            {"extended_metadata_type_id": metadata[0], "attribute_map": metadata[1]}
            if metadata
            else None
        ),
    }


def _messages(result: Any) -> list[str]:
    return [message for _, message in result.notes]


def test_an_unchanged_dataset_pushed_again_reports_what_the_first_push_did() -> None:
    # The Assay's Registered Data file value is a URL in the dataset and a
    # DataFile id on SEEK; the Study's nested location type holds its site
    # fields. Neither may read as a change.
    first_seek = _seek()
    first = sync_dataset_to_seek(first_seek, _dataset(), project_id="1")
    assert first.notes, "the dataset's not_in_seek field is a value not sent"

    again = sync_dataset_to_seek(_held_after(first_seek), _dataset(), project_id="1")

    assert again.reused, "the second push must reuse the first push's records"
    assert _messages(again) == _messages(first)


def test_a_description_edited_since_the_first_push_is_listed_with_both_values() -> None:
    first_seek = _seek()
    sync_dataset_to_seek(first_seek, _dataset(), project_id="1")

    again = sync_dataset_to_seek(
        _held_after(first_seek),
        _dataset(description="Two cultivars, revised."),
        project_id="1",
    )

    assert (
        "Investigation 'inv' already on SEEK (investigation 2) — description: "
        "'Two cultivars.' there, 'Two cultivars, revised.' here"
    ) in _messages(again)


def test_an_extended_metadata_value_edited_since_the_first_push_is_listed() -> None:
    first_seek = _seek()
    sync_dataset_to_seek(first_seek, _dataset(), project_id="1")
    second = _held_after(first_seek)
    ((study_key, held),) = [
        (key, value) for key, value in second.held.items() if key[0] == "studies"
    ]
    held["extended_attributes"]["attribute_map"]["location"]["latitude"] = "52.10"

    again = sync_dataset_to_seek(second, _dataset(), project_id="1")

    assert (
        f"Study 'study' already on SEEK (study {study_key[1]}) — location.latitude: "
        "'52.10' there, '51.98' here"
    ) in _messages(again)
