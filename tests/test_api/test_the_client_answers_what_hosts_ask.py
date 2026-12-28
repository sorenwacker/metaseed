"""The client answers what the hosts ask of the engine today (ADR 008, #484).

The web UI, the MCP server, the CLI, the repositories, the adapters and
metaseed-hub read the per-type schema and a handful of engine members. Each
becomes a client contract here, so they can move off the engine (step 3) and
the engine can sit behind the client.
"""

from __future__ import annotations

import pytest

from metaseed import MetaseedClient, MetaseedError

SPEC = {
    "version": "1.0",
    "name": "test-host-contracts",
    "root_entity": "Study",
    "entities": {
        "Study": {
            "fields": [
                {
                    "name": "study_id",
                    "type": "string",
                    "required": True,
                    "is_identifier": True,
                },
                {"name": "title", "type": "string"},
                {"name": "year", "type": "integer"},
                {"name": "sources", "type": "list", "items": "Source", "owns": True},
                {"name": "units", "type": "list", "items": "Unit", "owns": True},
                {"name": "lead", "type": "entity", "items": "Person", "owns": True},
                {"name": "funder", "type": "entity", "items": "Person", "owns": True},
            ]
        },
        "Source": {
            "fields": [
                {
                    "name": "Source Name",
                    "type": "string",
                    "required": True,
                    "is_identifier": True,
                },
            ]
        },
        "Person": {
            "fields": [
                {
                    "name": "name",
                    "type": "string",
                    "required": True,
                    "is_identifier": True,
                },
            ]
        },
        "Unit": {
            "fields": [
                {
                    "name": "unit_id",
                    "type": "string",
                    "required": True,
                    "is_identifier": True,
                },
                {
                    "name": "Input",
                    "type": "list",
                    "items": "string",
                    "reference": "Source",
                },
                {"name": "study_ref", "type": "string", "reference": "Study.study_id"},
                {
                    "name": "replaces",
                    "type": "string",
                    "reference": "Unit.unit_id",
                    "reference_scope": "external",
                },
            ]
        },
    },
}

DOCUMENT = {
    "study_id": "S1",
    "title": "Drought",
    "sources": [{"Source Name": "Col-0"}],
    "units": [{"unit_id": "U1", "Input": ["Col-0"], "study_ref": "S1"}],
}


def _client() -> MetaseedClient:
    return MetaseedClient.from_spec(SPEC)


def test_the_schema_names_nesting_children_references_and_identifier() -> None:
    study = _client().get_entity_schema("Study")
    unit = _client().get_entity_schema("Unit")

    assert dict(study.nested_fields) == {
        "sources": "Source",
        "units": "Unit",
        "lead": "Person",
        "funder": "Person",
    }
    assert dict(study.child_fields) == dict(study.nested_fields)
    assert study.identifier_field == "study_id"
    assert dict(unit.reference_fields) == {
        "Input": ("Source", "Source Name"),
        "study_ref": ("Study", "study_id"),
        "replaces": ("Unit", "unit_id"),
    }


def test_the_schema_mappings_cannot_be_changed() -> None:
    study = _client().get_entity_schema("Study")

    with pytest.raises(TypeError):
        study.nested_fields["extra"] = "Source"  # type: ignore[index]


def test_a_field_holding_one_entity_is_told_apart_from_a_list() -> None:
    client = _client()

    assert client.holds_exactly_one("Study", "lead") is True
    assert client.holds_exactly_one("Study", "units") is False


def test_the_parent_field_for_a_child_is_chosen_or_refused() -> None:
    client = _client()

    assert client.choose_parent_field("Study", "Unit") == "units"
    assert client.choose_parent_field("Study", "Person", "funder") == "funder"
    with pytest.raises(MetaseedError) as refused:
        client.choose_parent_field("Study", "Person")
    assert isinstance(refused.value, ValueError)
    assert "lead" in str(refused.value) and "funder" in str(refused.value)


def test_a_nested_document_loads_and_its_entity_data_carries_its_children() -> None:
    client = _client()

    count = client.load_nested(DOCUMENT)

    assert count == 3
    (root,) = client.get_roots()
    data = client.get_entity_data(root.id, with_children=True)
    assert [s["Source Name"] for s in data["sources"]] == ["Col-0"]
    assert [u["unit_id"] for u in data["units"]] == ["U1"]
    assert not client.get_entity_data(root.id).get("sources")


def test_the_graph_view_draws_containment_and_references() -> None:
    client = _client()
    client.load_nested(DOCUMENT)

    graph = client.to_graph()

    groups = sorted(node.get("group") for node in graph["nodes"])
    assert groups == ["Source", "Study", "Unit"]
    assert len(graph["edges"]) >= 3


def test_the_profile_spec_is_a_copy() -> None:
    client = _client()

    spec = client.profile_spec
    spec.entities.pop("Unit")

    assert "Unit" in client.profile_spec.entities
    assert client.get_entity_schema("Unit").name == "Unit"


def test_data_is_checked_against_the_model_without_being_stored() -> None:
    client = _client()

    values = client.check_data("Study", {"study_id": "S1", "title": "Drought"})

    assert values["study_id"] == "S1" and values["title"] == "Drought"
    assert client.get_roots() == []


def test_data_the_model_refuses_names_the_field() -> None:
    from metaseed.api.errors import ValidationError

    with pytest.raises(ValidationError) as refused:
        _client().check_data("Study", {"study_id": "S1", "year": "last spring"})

    assert [error["field"] for error in refused.value.errors] == ["year"]


def test_the_parent_links_of_a_type_leave_out_list_references() -> None:
    client = _client()

    assert client.parent_links("Unit", "Study") == {"study_ref": "study_id"}
    assert client.parent_links("Unit", "Source") == {}


def test_the_root_entity_is_the_profile_s() -> None:
    assert _client().root_entity == "Study"


def test_the_tree_carries_each_record_s_values_and_parent_in_one_call() -> None:
    client = _client()
    client.load_nested(DOCUMENT)

    (root,) = client.get_tree()
    unit = next(child for child in root.children if child.entity_type == "Unit")

    assert root.data["title"] == "Drought" and root.parent_id is None
    assert unit.data["unit_id"] == "U1" and unit.parent_id == root.id
    with pytest.raises(TypeError):
        unit.data["unit_id"] = "U2"  # type: ignore[index]


def test_one_field_of_the_schema_is_looked_up_by_name() -> None:
    schema = _client().get_entity_schema("Unit")

    assert schema.field("study_ref").reference == "Study.study_id"
    assert schema.field("Input").items == "string"
    with pytest.raises(KeyError, match="no_such_field"):
        schema.field("no_such_field")


def test_a_record_not_stored_is_labelled_as_a_stored_one_would_be() -> None:
    client = _client()
    client.load_nested(DOCUMENT)
    (root,) = client.get_tree()

    assert (
        client.label_of("Study", {"study_id": "S1", "title": "Drought"}) == root.label
    )


def test_the_parent_a_reference_names_is_found_before_the_record_is_stored() -> None:
    client = _client()
    client.load_nested(DOCUMENT)
    (root,) = client.get_tree()

    assert (
        client.parent_named_by("Unit", {"unit_id": "U9", "study_ref": "S1"}) == root.id
    )
    assert client.parent_named_by("Unit", {"unit_id": "U9", "study_ref": "S7"}) is None


def test_a_type_the_profile_lacks_has_no_schema_to_find() -> None:
    client = _client()

    assert client.find_entity_schema("unit").name == "Unit"
    assert client.find_entity_schema("Sample") is None


def test_a_reference_that_may_resolve_elsewhere_is_named_by_the_schema() -> None:
    schema = _client().get_entity_schema("Unit")

    assert schema.external_reference_fields == frozenset({"replaces"})
    assert "study_ref" in schema.reference_fields


def test_a_record_is_named_by_its_scalar_identifier() -> None:
    client = _client()

    assert client.identifier_of("Study", {"study_id": "S1", "title": "T"}) == "S1"
    assert client.identifier_of("Study", {"title": "a draft"}) is None
    assert client.identifier_of("Study", {"study_id": {"nested": "dict"}}) is None
