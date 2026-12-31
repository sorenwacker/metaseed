"""A profile's Extended Metadata Types, as files an administrator uploads (#521).

SEEK's upload of an Extended Metadata Type takes the instance's numeric id for
every vocabulary and nested type, so the files are built against the connected
instance, in the order the references allow. See docs/guides/seek-export.md,
*Install the Extended Metadata Types*.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest
import yaml
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.seek.model_export import (
    ModelExportError,
    entities_without_type,
    metadata_vocabularies,
    read_instance,
    type_definitions,
    type_states,
)

_SEEK_SCHEMA = json.loads(
    (
        Path(__file__).parent.parent
        / "fixtures"
        / "seek"
        / "extended_metadata_type_schema.json"
    ).read_text()
)
"""SEEK 1.18.3's lib/seek/extended_metadata_type/extended_metadata_type_schema.json."""

_YES_NO_DEPENDS = ["Yes", "No", "It depends"]
_PLATFORMS = ["Illumina", "PacBio"]


def _field(name: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "type": "string", **extra}


def _spec() -> dict[str, Any]:
    return {
        "name": "test-model",
        "version": "1.3.0",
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
                    _field("description"),
                    _field("study_id", label="Study id"),
                    _field("site_latitude", label="Latitude"),
                    _field("cultural_practices", seek_attribute_type="Text"),
                    _field(
                        "access_commercial_use",
                        constraints={"enum": _YES_NO_DEPENDS},
                        seek_controlled_vocab="yes_no_depends",
                    ),
                    _field(
                        "access_teaching_use",
                        constraints={"enum": _YES_NO_DEPENDS},
                        seek_controlled_vocab="yes_no_depends",
                    ),
                    {"name": "assays", "type": "list", "items": "Assay"},
                    {"name": "others", "type": "list", "items": "Other"},
                ],
                "seek": {
                    "role": "Study",
                    "extended_metadata": "Test study 1.3.0",
                    "extended_metadata_groups": {
                        "site": "location_m",
                        "access": "data_access_protocol",
                    },
                },
            },
            "Assay": {
                "fields": [
                    _field("title"),
                    _field("assay_class"),
                    _field("platform", constraints={"enum": _PLATFORMS}),
                ],
                "seek": {"role": "Assay", "extended_metadata": "Test assay 1.3.0"},
            },
            "Other": {
                "fields": [_field("title"), _field("instrument")],
                "seek": {"role": "Assay"},
            },
        },
    }


def _profile(spec: dict[str, Any] | None = None):
    return MetaseedClient.from_spec(spec or _spec()).profile_spec


def _by_title(definitions) -> dict[str, Any]:
    return {d.title: d for d in definitions}


class _Seek:
    """The reads ``read_instance`` makes, answered from fixed data."""

    def __init__(self, types=(), vocabularies=()) -> None:
        self.types = list(types)
        self.vocabularies = {v["id"]: v for v in vocabularies}

    def extended_metadata_type_details(self) -> list[dict[str, Any]]:
        return self.types

    def controlled_vocab_ids_by_title(self) -> dict[str, list[str]]:
        ids: dict[str, list[str]] = {}
        for vocabulary in self.vocabularies.values():
            ids.setdefault(vocabulary["title"], []).append(vocabulary["id"])
        return ids

    def controlled_vocab_terms(self, vocabulary_id: str) -> list[str]:
        return self.vocabularies[vocabulary_id]["terms"]

    def template_ids_per_title(self) -> dict[str, list[str]]:
        """No ISA Templates installed."""
        return {}

    def template_attribute_ids(self, template_id: str) -> dict[str, str]:
        """No ISA Templates installed, so no Template has columns."""
        raise KeyError(template_id)


_VOCABULARIES = [
    {"id": "11", "title": "yes_no_depends", "terms": _YES_NO_DEPENDS},
    # Same title, other terms, newer: an older model's vocabulary must not be taken.
    {"id": "12", "title": "yes_no_depends", "terms": ["Yes", "No"]},
    {"id": "13", "title": "test-model Assay.platform", "terms": _PLATFORMS},
]


def _nested(type_id: str, title: str, attributes: list[tuple]) -> dict[str, Any]:
    return {
        "id": type_id,
        "title": title,
        "supported_type": "ExtendedMetadata",
        "attributes": [
            {"title": t, "type": kind, "vocabulary_id": cv, "linked_id": None}
            for t, kind, cv in attributes
        ],
    }


_ACCESS = [
    ("commercial_use", "Controlled Vocabulary", "11"),
    ("teaching_use", "Controlled Vocabulary", "11"),
]
_INSTALLED_NESTED = [
    _nested("21", "location", [("latitude", "String", None)]),
    # Same title as ours, other attributes: an older model's nested type.
    _nested("22", "data_access_protocol", [("commercial_use", "String", None)]),
    _nested("23", "data_access_protocol", _ACCESS),
]


def _states(seek: _Seek):
    definitions = type_definitions(_profile())
    return type_states(definitions, read_instance(seek, definitions))


def _state(states, title):
    return next(s for s in states if s.definition.title == title)


def test_nested_types_come_before_the_types_that_link_them() -> None:
    titles = [d.title for d in type_definitions(_profile())]

    assert titles == [
        "location",
        "data_access_protocol",
        "Test study 1.3.0",
        "Test assay 1.3.0",
    ]


def test_a_study_type_holds_its_own_fields_and_links_its_nested_types() -> None:
    study = _by_title(type_definitions(_profile()))["Test study 1.3.0"]

    assert study.supported_type == "Study"
    assert [a["title"] for a in study.attributes] == [
        "study_id",
        "location_m",
        "cultural_practices",
        "data_access_protocol",
    ]
    attributes = {a["title"]: a for a in study.attributes}
    assert attributes["study_id"]["label"] == "Study id"
    assert attributes["location_m"]["type"] == "Linked Extended Metadata"
    assert attributes["location_m"]["link"] == "location"
    # The SEEK attribute type a field declares wins, as on a template column.
    assert attributes["cultural_practices"]["type"] == "Text"


def test_a_nested_type_takes_the_group_s_fields_without_the_prefix() -> None:
    access = _by_title(type_definitions(_profile()))["data_access_protocol"]

    assert access.supported_type == "ExtendedMetadata"
    assert access.attributes[0] == {
        "title": "commercial_use",
        "type": "Controlled Vocabulary",
        "cv": "yes_no_depends",
        "required": False,
    }


def test_an_assay_type_leaves_out_seek_s_own_assay_attributes() -> None:
    assay = _by_title(type_definitions(_profile()))["Test assay 1.3.0"]

    assert [a["title"] for a in assay.attributes] == ["platform"]
    assert assay.attributes[0]["cv"] == "test-model Assay.platform"


def test_the_vocabularies_the_types_use_are_listed_once_each() -> None:
    assert metadata_vocabularies(_profile()) == {
        "yes_no_depends": _YES_NO_DEPENDS,
        "test-model Assay.platform": _PLATFORMS,
    }


def test_two_fields_naming_one_vocabulary_must_agree_on_its_terms() -> None:
    spec = _spec()
    spec["entities"]["Study"]["fields"][6]["constraints"] = {"enum": ["Yes", "No"]}

    with pytest.raises(ModelExportError, match="yes_no_depends"):
        type_definitions(_profile(spec))


def test_an_entity_with_metadata_but_no_type_is_listed() -> None:
    assert entities_without_type(_profile()) == ["Other"]


def test_set_up_creates_the_vocabularies_of_the_types() -> None:
    from metaseed.seek.provision import build_provisioning_plan

    titles = {cv.title for cv in build_provisioning_plan(_profile()).cvs}

    assert {"yes_no_depends", "test-model Assay.platform"} <= titles


def test_on_an_empty_instance_every_type_waits_for_what_it_references() -> None:
    states = _states(_Seek())

    access = _state(states, "data_access_protocol")
    study = _state(states, "Test study 1.3.0")
    assert (access.state, access.waiting_for) == (
        "waiting",
        ["vocabulary yes_no_depends"],
    )
    assert access.document is None
    assert study.state == "waiting"
    assert "nested type data_access_protocol" in study.waiting_for


def test_a_ready_nested_type_names_the_vocabulary_with_its_terms_by_id() -> None:
    states = _states(_Seek(vocabularies=_VOCABULARIES))

    access = _state(states, "data_access_protocol")
    assert access.state == "ready"
    attribute = access.document["attributes"][0]
    assert attribute["ID"] == 11
    assert "cv" not in attribute
    jsonschema.validate(access.document, _SEEK_SCHEMA)
    # Its nested types are not installed yet, so the study still waits.
    assert _state(states, "Test study 1.3.0").state == "waiting"


def test_a_nested_type_is_found_by_its_content_not_its_title() -> None:
    states = _states(_Seek(_INSTALLED_NESTED, _VOCABULARIES))

    access = _state(states, "data_access_protocol")
    assert (access.state, access.type_id) == ("installed", "23")
    study = _state(states, "Test study 1.3.0")
    assert study.state == "ready"
    links = {a["title"]: a.get("ID") for a in study.document["attributes"]}
    assert links["data_access_protocol"] == 23
    assert links["location_m"] == 21
    jsonschema.validate(study.document, _SEEK_SCHEMA)


def _top(
    type_id: str, title: str, supported: str, attributes: list[tuple]
) -> dict[str, Any]:
    return {
        "id": type_id,
        "title": title,
        "supported_type": supported,
        "attributes": [
            {"title": t, "type": kind, "vocabulary_id": cv, "linked_id": link}
            for t, kind, cv, link in attributes
        ],
    }


_ASSAY = _top(
    "30",
    "Test assay 1.3.0",
    "Assay",
    [("platform", "Controlled Vocabulary", "13", None)],
)


def _study(type_id: str, access_id: str) -> dict[str, Any]:
    linked = "Linked Extended Metadata"
    return _top(
        type_id,
        "Test study 1.3.0",
        "Study",
        [
            ("study_id", "String", None, None),
            ("location_m", linked, None, "21"),
            ("cultural_practices", "Text", None, None),
            ("data_access_protocol", linked, None, access_id),
        ],
    )


def test_an_assay_type_with_its_title_and_attributes_is_installed() -> None:
    states = _states(_Seek([_ASSAY], _VOCABULARIES))

    assay = _state(states, "Test assay 1.3.0")
    assert (assay.state, assay.type_id, assay.differing_ids) == ("installed", "30", [])


def test_an_assay_type_with_its_title_but_other_attributes_is_not_installed() -> None:
    stale = _top(
        "31", "Test assay 1.3.0", "Assay", [("platform", "String", None, None)]
    )

    assay = _state(_states(_Seek([stale], _VOCABULARIES)), "Test assay 1.3.0")

    assert (assay.state, assay.type_id) == ("ready", None)
    assert assay.differing_ids == ["31"]


def test_a_study_type_linking_a_stale_nested_type_is_not_installed() -> None:
    # 22 is the older data_access_protocol; the profile's is 23.
    stale = _study("40", "22")

    study = _state(
        _states(_Seek([*_INSTALLED_NESTED, stale], _VOCABULARIES)), "Test study 1.3.0"
    )

    assert (study.state, study.differing_ids) == ("ready", ["40"])


def test_of_two_study_types_of_one_title_the_matching_one_is_installed() -> None:
    types = [*_INSTALLED_NESTED, _study("41", "23"), _study("42", "22")]

    study = _state(_states(_Seek(types, _VOCABULARIES)), "Test study 1.3.0")

    assert (study.state, study.type_id, study.differing_ids) == (
        "installed",
        "41",
        ["42"],
    )


def test_the_client_reads_nested_types_the_index_leaves_out() -> None:
    from metaseed.seek.client import SeekClient

    detail = {
        "1": ("location", "ExtendedMetadata", None),
        "2": ("Test study 1.3.0", "Study", "1"),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/extended_metadata_types":
            row = {"id": "2", "attributes": {"title": "Test study 1.3.0"}}
            return httpx.Response(200, json={"data": [row]})
        type_id = path.rsplit("/", 1)[-1]
        if type_id not in detail:
            return httpx.Response(404, json={"errors": []})
        title, supported_type, linked = detail[type_id]
        attribute = {
            "title": "a",
            "sample_attribute_type": {"title": "String"},
            "sample_controlled_vocab_id": None,
            "linked_extended_metadata_type_id": linked,
            "pid": "http://schema.org/a",
        }
        body = {
            "id": type_id,
            "attributes": {
                "title": title,
                "supported_type": supported_type,
                "enabled": type_id != "1",
                "extended_metadata_attributes": [attribute],
            },
        }
        return httpx.Response(200, json={"data": body})

    client = SeekClient(
        "http://seek.test",
        token="k",  # noqa: S106 — a fake for the mock transport, not a secret
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    types = {t["title"]: t for t in client.extended_metadata_type_details()}

    assert types["location"]["supported_type"] == "ExtendedMetadata"
    assert types["Test study 1.3.0"]["attributes"][0]["linked_id"] == "1"
    # SEEK identifies a FAIR Data Station type by its PIDs, and uses an enabled
    # one only (#607).
    assert types["Test study 1.3.0"]["attributes"][0]["pid"] == "http://schema.org/a"
    assert types["Test study 1.3.0"]["enabled"] is True
    assert types["location"]["enabled"] is False


def _install(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    target = tmp_path / "metaseed" / "specs" / "test-model" / "1.3.0"
    target.mkdir(parents=True)
    (target / "profile.yaml").write_text(yaml.safe_dump(_spec()))


def test_the_cli_writes_the_ready_files_and_lists_the_rest(
    tmp_path: Path, monkeypatch
) -> None:
    import metaseed.seek.cli as seek_cli

    _install(tmp_path, monkeypatch)
    monkeypatch.setattr(seek_cli, "_client", lambda: _Seek(vocabularies=_VOCABULARIES))
    out = tmp_path / "types"
    args = ["extended-metadata", "-p", "test-model", "-v", "1.3.0", "-o", str(out)]

    result = CliRunner().invoke(seek_cli.app, args)

    assert result.exit_code == 0, result.output
    access = json.loads((out / "1-nested_data_access_protocol.json").read_text())
    assert access["attributes"][0]["ID"] == 11
    assert not (out / "2-test_study_1_3_0.json").exists()
    assert "waiting" in result.output
    assert "Other" in result.output


def _web(tmp_path: Path, monkeypatch, seek: _Seek):
    from fastapi.testclient import TestClient

    from metaseed.session.state import AppState
    from metaseed.settings import Settings
    from metaseed.ui.app import create_app

    _install(tmp_path, monkeypatch)
    monkeypatch.setattr("metaseed.seek.client_from_settings", lambda _c: seek)
    app = create_app(AppState(profile="isa", version="1.0"))
    app.state.settings = Settings(tmp_path / "settings.json")
    app.state.settings.set_adapter_config(
        "seek", {"url": "http://seek.test", "api_key": "k"}
    )
    return TestClient(app)


_PARAMS = {"profile": "test-model", "version": "1.3.0"}


def test_the_seek_page_lists_each_type_with_its_state(
    tmp_path: Path, monkeypatch
) -> None:
    client = _web(tmp_path, monkeypatch, _Seek(_INSTALLED_NESTED, _VOCABULARIES))

    page = client.get("/seek").text
    listing = client.get("/seek/extended-metadata", params=_PARAMS)

    # Sends the profile and version chosen on the page, so it cannot disagree.
    button = re.search(r'<button[^>]*data-testid="seek-emt-check"[^>]*>', page)
    assert button is not None
    assert 'hx-include="#seek-profile,#seek-version"' in button.group(0)
    assert listing.status_code == 200
    assert 'data-testid="seek-emt-state-installed"' in listing.text
    assert 'data-testid="seek-emt-state-ready"' in listing.text
    assert "/seek/extended-metadata/file" in listing.text
    assert "Other" in listing.text


def test_the_seek_page_names_a_type_of_the_title_with_other_attributes(
    tmp_path: Path, monkeypatch
) -> None:
    stale = _top(
        "31", "Test assay 1.3.0", "Assay", [("platform", "String", None, None)]
    )
    client = _web(tmp_path, monkeypatch, _Seek([stale], _VOCABULARIES))

    listing = client.get("/seek/extended-metadata", params=_PARAMS).text

    row = listing.split("Test assay 1.3.0")[1].split("</tr>")[0]
    assert 'data-testid="seek-emt-state-ready"' in row
    assert "id 31" in row and "other attributes" in row


def test_the_seek_page_serves_a_ready_file_and_refuses_the_rest(
    tmp_path: Path, monkeypatch
) -> None:
    client = _web(tmp_path, monkeypatch, _Seek(vocabularies=_VOCABULARIES))

    def get(title: str):
        return client.get(
            "/seek/extended-metadata/file", params={**_PARAMS, "title": title}
        )

    ready = get("data_access_protocol")
    waiting = get("Test study 1.3.0")

    assert ready.status_code == 200
    assert "attachment" in ready.headers["content-disposition"]
    jsonschema.validate(ready.json(), _SEEK_SCHEMA)
    assert waiting.status_code == 409
    assert "nested type location" in waiting.text
    assert get("nope").status_code == 404


def test_set_up_does_not_reuse_a_vocabulary_of_the_title_with_other_terms() -> None:
    from metaseed.seek.provision import (
        build_provisioning_plan,
        execute_provisioning_plan,
    )

    class _Provisioner(_Seek):
        def __init__(self) -> None:
            super().__init__(vocabularies=[_VOCABULARIES[1]])  # "Yes", "No" only
            self.created: list[tuple[str, list[str]]] = []

        def find_controlled_vocab_id_by_title(self, title: str) -> str | None:
            return next(iter(self.controlled_vocab_ids_by_title().get(title, [])), None)

        def create_controlled_vocab(self, *, title, terms, **_kwargs) -> str:
            self.created.append((title, [t["label"] for t in terms]))
            return str(100 + len(self.created))

    seek = _Provisioner()
    execute_provisioning_plan(seek, build_provisioning_plan(_profile()), project_id="1")

    assert ("yes_no_depends", _YES_NO_DEPENDS) in seek.created


def test_check_seek_reads_the_type_ids_concurrently_and_each_once() -> None:
    """The ids were read one after another, so Check SEEK slowed by one round
    trip per type the instance holds (#532). SEEK lists no nested types, so
    every id is still read; the reads now overlap."""
    import threading
    import time
    from collections import Counter

    from metaseed.seek.client import _TYPE_SCAN_GAP, SeekClient

    reads: Counter[str] = Counter()
    in_flight = [0, 0]  # now, highest
    lock = threading.Lock()

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/extended_metadata_types":
            return httpx.Response(
                200, json={"data": [{"id": "30", "attributes": {"title": "t"}}]}
            )
        type_id = path.rsplit("/", 1)[-1]
        with lock:
            reads[type_id] += 1
            in_flight[0] += 1
            in_flight[1] = max(in_flight)
        time.sleep(0.01)
        with lock:
            in_flight[0] -= 1
        if int(type_id) > 30:
            return httpx.Response(404, json={"errors": []})
        body = {
            "id": type_id,
            "attributes": {"title": f"t{type_id}", "supported_type": "Study"},
        }
        return httpx.Response(200, json={"data": body})

    client = SeekClient(
        "http://seek.test",
        token="k",  # noqa: S106 — a fake for the mock transport, not a secret
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    types = client.extended_metadata_type_details()

    assert [t["id"] for t in types] == [str(i) for i in range(1, 31)]
    assert set(reads.values()) == {1}
    assert max(int(i) for i in reads) <= 30 + _TYPE_SCAN_GAP + 8
    assert in_flight[1] > 1


def test_a_vocabulary_with_the_terms_in_another_order_is_the_one() -> None:
    """The order of a SEEK vocabulary only orders its display; the CropXR
    staging instance holds the profile's 249 countries in another order (#546)."""
    reordered = [
        {
            "id": "11",
            "title": "yes_no_depends",
            "terms": list(reversed(_YES_NO_DEPENDS)),
        },
        {"id": "12", "title": "yes_no_depends", "terms": ["Yes", "No"]},
        {"id": "13", "title": "test-model Assay.platform", "terms": _PLATFORMS},
    ]

    access = _state(_states(_Seek(vocabularies=reordered)), "data_access_protocol")

    assert access.state == "ready"
    assert access.document["attributes"][0]["ID"] == 11


def test_set_up_reuses_a_vocabulary_with_the_terms_in_another_order() -> None:
    """Set up compared terms in order, so it made a second vocabulary of the
    title beside one holding the same terms (#546)."""
    from metaseed.seek.provision import (
        build_provisioning_plan,
        execute_provisioning_plan,
    )

    class _Provisioner(_Seek):
        def __init__(self) -> None:
            super().__init__(
                vocabularies=[
                    {
                        "id": "11",
                        "title": "yes_no_depends",
                        "terms": list(reversed(_YES_NO_DEPENDS)),
                    }
                ]
            )
            self.created: list[str] = []

        def find_controlled_vocab_id_by_title(self, title: str) -> str | None:
            return next(iter(self.controlled_vocab_ids_by_title().get(title, [])), None)

        def create_controlled_vocab(self, *, title, terms, **_kwargs) -> str:
            self.created.append(title)
            return str(100 + len(self.created))

    seek = _Provisioner()
    execute_provisioning_plan(seek, build_provisioning_plan(_profile()), project_id="1")

    assert "yes_no_depends" not in seek.created
