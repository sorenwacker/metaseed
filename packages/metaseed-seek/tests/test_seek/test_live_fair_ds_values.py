"""On a real SEEK, values of any type fill a FAIR Data Station type as text (#594).

SEEK builds every attribute of a type made from the model TTL as a String. The
sync fills such a type, ``FDS <Level> - <profile> <version>``, when no type of
the entity's own title is installed, and sends field values as they are typed.
This pushes an integer, a float and a boolean into those String attributes and
reads them back.

Marked ``network`` and skipped by the default run; set ``SEEK_URL`` and an
administrator's ``SEEK_API_KEY`` or ``SEEK_AUTH`` as for ``test_live.py``, on a
SEEK with *FAIR Data Station* enabled. The test installs the profile's ISA
Templates and its FDS Study type once: SEEK cannot delete an installed
template, so the profile name is fixed and both stay on the instance.
"""

from __future__ import annotations

import copy
import html
import json
import re
import uuid

import pytest

from metaseed import MetaseedClient
from metaseed.seek import sync_dataset_to_seek
from metaseed.seek.fairds import to_fair_data_station_model_rdf
from metaseed.seek.roles import fair_ds_extended_metadata_title

from .test_live import _install_profile_templates, _seek_client, created_in_seek

pytestmark = pytest.mark.network

__all__ = ["created_in_seek"]


def _field(name: str, kind: str) -> dict[str, str]:
    return {"name": name, "type": kind}


# The Study names a type of its own that is never installed, so the sync falls
# back to the FDS type built from the model TTL.
_SPEC = {
    "name": "test-fds-values",
    "version": "1.0",
    "root_entity": "Investigation",
    "entities": {
        "Investigation": {
            "seek": {"role": "Investigation"},
            "fields": [
                _field("identifier", "string"),
                _field("title", "string"),
                {"name": "studies", "type": "list", "items": "Study"},
            ],
        },
        "Study": {
            "seek": {"role": "Study", "extended_metadata": "test-fds-values study"},
            "fields": [
                _field("identifier", "string"),
                _field("title", "string"),
                _field("plot_count", "integer"),
                _field("mean_height", "float"),
                _field("irrigated", "boolean"),
            ],
        },
    },
}


def _upload_model_ttl(seek, profile) -> list[str]:
    """Create the types SEEK previews for the profile's model .ttl, the way an
    administrator does: SEEK previews the types of the uploaded file, then
    creates the previewed ones on a second submit. Returns their titles.

    SEEK previews no type whose attribute PIDs match an installed one's, under
    whatever title that one has (#607), so the list can be empty."""
    preview = seek._send(
        "POST",
        "/extended_metadata_types/create_from_fair_ds_ttl",
        headers={"Accept": "text/html"},
        files={
            "emt_fair_ds_ttl_file": (
                "model.ttl",
                to_fair_data_station_model_rdf(profile).encode(),
                "text/turtle",
            )
        },
    )
    assert preview.status_code == 200, preview.status_code
    documents = [
        html.unescape(value)
        for value in re.findall(
            r'name="emt_jsons\[\]"[^>]*value="([^"]*)"', preview.text
        )
    ]
    if not documents:
        return []
    titles = [json.loads(d)["title"] for d in documents]
    created = seek._send(
        "POST",
        "/extended_metadata_types/submit_jsons",
        headers={"Accept": "text/html"},
        data={"emt_jsons[]": documents, "emt_titles[]": titles},
        follow_redirects=False,
    )
    assert created.status_code < 400, created.status_code
    return titles


def _install_fair_ds_types(seek, profile) -> str:
    """The id of the profile's FDS Study type, created from its .ttl if absent."""
    title = fair_ds_extended_metadata_title("Study", profile.name, profile.version)
    if title not in seek.extended_metadata_type_ids():
        assert title in _upload_model_ttl(seek, profile), (
            "SEEK reused an installed type instead of creating " + title
        )
    return seek.extended_metadata_type_ids()[title]


def _push_study(seek, spec: dict, created_in_seek) -> dict:
    """Push one Investigation and Study with an integer, a float and a boolean;
    return the Study's stored Extended Metadata."""
    run = uuid.uuid4().hex[:6]
    client = MetaseedClient.from_spec(spec)
    investigation = client.create_entity(
        "Investigation",
        {"identifier": f"I-{run}", "title": f"test fds values {run}"},
        skip_validation=True,
    )
    client.create_entity(
        "Study",
        {
            "identifier": f"S-{run}",
            "title": f"test fds values study {run}",
            "plot_count": 12,
            "mean_height": 1.5,
            "irrigated": True,
        },
        parent_id=investigation.id,
        skip_validation=True,
    )
    result = sync_dataset_to_seek(seek, client, project_id=seek.default_project_id())
    created_in_seek.track(seek, result)
    assert not result.errors, result.errors
    study_id = next(iter(result.studies.values()))
    return seek.get(f"/studies/{study_id}")["data"]["attributes"]["extended_attributes"]


def test_values_of_any_type_fill_a_fair_ds_type_as_text(created_in_seek):
    # SEEK answers the TTL preview after running SPARQL over the file: slow.
    seek = _seek_client(timeout=600)
    profile = MetaseedClient.from_spec(_SPEC).facade.profile_spec
    _install_profile_templates(seek, profile)
    type_id = _install_fair_ds_types(seek, profile)

    stored = _push_study(seek, _SPEC, created_in_seek)

    assert stored["extended_metadata_type_id"] == type_id
    assert stored["attribute_map"] == {
        "plot_count": "12",
        "mean_height": "1.5",
        "irrigated": "true",
    }


def _variant(name: str, *, terms: bool) -> dict:
    """``_SPEC`` under another name; with ``terms``, its Study fields carry
    ontology_term IRIs, which become their property IRIs (#609)."""
    spec = copy.deepcopy(_SPEC)
    spec["name"] = name
    spec["entities"]["Study"]["seek"]["extended_metadata"] = f"{name} study"
    if terms:
        for field in spec["entities"]["Study"]["fields"]:
            field["ontology_term"] = f"http://example.org/terms/{field['name']}"
    return spec


def test_a_type_seek_reuses_under_another_profile_s_title_is_filled(
    created_in_seek,
):
    """Two profiles whose Study fields name the same terms: SEEK creates no
    Study type from the second's .ttl, since the first's has the same attribute
    PIDs, and the sync fills that one (#607, #609)."""
    seek = _seek_client(timeout=600)
    first = MetaseedClient.from_spec(
        _variant("test-fds-shared-a", terms=True)
    ).facade.profile_spec
    _install_profile_templates(seek, first)
    type_id = _install_fair_ds_types(seek, first)
    spec = _variant("test-fds-shared-b", terms=True)
    second = MetaseedClient.from_spec(spec).facade.profile_spec
    _install_profile_templates(seek, second)
    own_title = fair_ds_extended_metadata_title("Study", second.name, second.version)

    assert own_title not in _upload_model_ttl(seek, second)
    assert own_title not in seek.extended_metadata_type_ids()

    stored = _push_study(seek, spec, created_in_seek)

    assert stored["extended_metadata_type_id"] == type_id
    assert stored["attribute_map"]["plot_count"] == "12"


def test_a_profile_sharing_only_field_names_gets_a_type_of_its_own(
    created_in_seek,
):
    """Field names alone no longer make two profiles one SEEK type: the
    second's .ttl creates its own Study type and the sync fills it (#609)."""
    seek = _seek_client(timeout=600)
    first = MetaseedClient.from_spec(_SPEC).facade.profile_spec
    _install_profile_templates(seek, first)
    first_type = _install_fair_ds_types(seek, first)
    spec = _variant("test-fds-separate", terms=False)
    second = MetaseedClient.from_spec(spec).facade.profile_spec
    _install_profile_templates(seek, second)

    own_type = _install_fair_ds_types(seek, second)
    stored = _push_study(seek, spec, created_in_seek)

    assert own_type != first_type
    assert stored["extended_metadata_type_id"] == own_type
    assert stored["attribute_map"]["plot_count"] == "12"
