"""An entity is created under a parent the dataset holds, in a field it names.

``create_entity`` passed ``parent_id`` to the store, which stored the node
under an id no node had: neither a root nor anyone's child, so ``validate()``
and every save, which start at the roots, never reached it. The call reported
success and the record vanished on the next save (review findings 9 and 21).
``create_entity`` also had no ``parent_field``, so a child of a parent holding
its type in several fields could not be created through the client at all,
and the engine's bare ``ValueError`` escaped instead of ``ParentFieldError``
(finding 10).
"""

from __future__ import annotations

import pytest

from metaseed import EntityNotFoundError, MetaseedClient, ParentFieldError
from metaseed.engine.entity_graph import EntityGraph


def _types(client: MetaseedClient) -> list[str]:
    """The type of every entity the client holds, the flat way a save lists them."""
    return [e["_type"] for e in client.serialize()["entities"]]


def test_an_unknown_parent_is_refused_and_nothing_is_created() -> None:
    client = MetaseedClient("miappe", "1.2")
    with pytest.raises(EntityNotFoundError) as refused:
        client.create_entity("Study", {}, parent_id="test-nope", skip_validation=True)
    assert refused.value.entity_id == "test-nope"
    assert _types(client) == []


def test_the_store_refuses_an_unknown_parent_for_every_caller() -> None:
    """The web interface and the repositories create through the store, not the client."""
    graph = EntityGraph("miappe", "1.2")
    with pytest.raises(ValueError, match="test-nope"):
        graph.add_entity("Study", {}, parent_id="test-nope", skip_validation=True)
    assert graph.list_entities() == []


def test_the_parent_field_is_named_through_the_client() -> None:
    client = MetaseedClient("health-ri-core", "2.0")
    catalog = client.create_entity("Catalog", {}, skip_validation=True)
    agent = client.create_entity(
        "Agent",
        {"name": "test-publisher"},
        parent_id=catalog.id,
        parent_field="publisher",
        skip_validation=True,
    )
    (root,) = client.get_tree()
    (child,) = root.children
    assert (child.id, child.parent_field) == (agent.id, "publisher")


def test_a_parent_holding_the_type_in_several_fields_needs_one_named() -> None:
    client = MetaseedClient("health-ri-core", "2.0")
    catalog = client.create_entity("Catalog", {}, skip_validation=True)
    with pytest.raises(ParentFieldError, match="publisher"):
        client.create_entity(
            "Agent", {"name": "test-agent"}, parent_id=catalog.id, skip_validation=True
        )
    assert _types(client) == ["Catalog"]
