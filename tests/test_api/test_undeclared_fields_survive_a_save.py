"""A stored value under a field the profile does not define survives a save.

The flat loader filtered every entity to its declared fields, so a value under
a field a later profile version renamed or removed was gone the next time the
web interface or the MCP server saved the dataset they loaded. A local CropXR
dataset lost 540 ``CombinedSample.factor_values`` that way. The value is kept,
written back, and reported by validation instead (docs/api/client.md).
"""

from __future__ import annotations

from metaseed import MetaseedClient

DATASET = {
    "profile": "miappe",
    "version": "1.2",
    "entities": [
        {
            "_type": "Investigation",
            "_node_id": "inv",
            "unique_id": "INV-1",
            "title": "Drought",
            "retired_note": "kept",
        },
    ],
}


def _loaded() -> MetaseedClient:
    client = MetaseedClient("miappe", "1.2")
    client.load(DATASET)
    return client


def _stored(client: MetaseedClient) -> dict:
    (entity,) = client.serialize()["entities"]
    return entity


def test_a_save_writes_the_value_back() -> None:
    assert _stored(_loaded())["retired_note"] == "kept"


def test_editing_the_declared_fields_keeps_it() -> None:
    client = _loaded()

    client.update_entity("inv", {"unique_id": "INV-1", "title": "Heat"})

    stored = _stored(client)
    assert stored["title"] == "Heat"
    assert stored["retired_note"] == "kept"


def test_the_entity_names_it_apart_from_its_declared_data() -> None:
    entity = _loaded().get_entity("inv")

    assert entity.undeclared == {"retired_note": "kept"}
    assert "retired_note" not in entity.data


def test_it_can_be_removed() -> None:
    client = _loaded()

    client.remove_undeclared("inv", "retired_note")

    assert client.get_entity("inv").undeclared == {}
    assert "retired_note" not in _stored(client)


def test_validation_names_the_type_it_is_not_a_field_of() -> None:
    result = _loaded().validate()

    (issue,) = [i for i in result.issues if i.field == "retired_note"]
    assert issue.entity_id == "inv"
    assert issue.kind == "value"
    assert "not a field of Investigation" in issue.message
