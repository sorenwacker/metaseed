"""A saved parent reference names a value the reload can find (review finding 20).

``to_dict`` named a parent by its ``unique_id`` or ``alias`` when it had one,
and the reader looked parents up by the declared identifier field only. An
entity with a ``unique_id`` that is not its identifier field therefore lost
its children on every save and reload: each became a root of its own.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.engine_of import engine_of

from metaseed.engine.entity_graph import EntityGraph

#: ``title`` is Project's identifier field (the first plain field); ``unique_id`` is not.
PROFILE = """\
spec_version: '0.1'
version: '1.0'
name: test-unique-id-not-identifier
display_name: Unique id not the identifier
description: An entity whose unique_id is not its identifier field.
root_entity: Project
entities:
  Project:
    description: A project.
    fields:
      - name: title
        type: string
      - name: unique_id
        type: string
      - name: items
        type: list
        items: Item
  Item:
    description: An item.
    fields:
      - name: name
        type: string
"""


@pytest.fixture
def graph(tmp_path: Path):
    path = tmp_path / "profile.yaml"
    path.write_text(PROFILE)
    return lambda: EntityGraph.from_yaml(path)


def _shape(graph: EntityGraph) -> list[tuple[str, list[str]]]:
    return [
        (root.entity_type, [child.entity_type for child in root.children])
        for root in graph.get_roots()
    ]


def test_the_hierarchy_survives_a_save_and_reload(graph) -> None:
    saved = graph()
    assert saved.get_helper("Project").identifier_field == "title"
    project = saved.add_entity("Project", {"title": "test-project", "unique_id": "P1"})
    saved.add_entity("Item", {"name": "test-item"}, parent_id=project.id)

    reloaded = graph()
    reloaded.load_from_dict(saved.to_dict())

    assert _shape(reloaded) == [("Project", ["Item"])]


def test_the_parent_is_named_by_its_identifier_field(graph) -> None:
    saved = graph()
    project = saved.add_entity("Project", {"title": "test-project", "unique_id": "P1"})
    saved.add_entity("Item", {"name": "test-item"}, parent_id=project.id)

    item = next(e for e in saved.to_dict() if e["_type"] == "Item")

    assert item["_parent_unique_id"] == "test-project"


def test_a_file_naming_the_parent_by_unique_id_still_loads_with_its_hierarchy(
    graph,
) -> None:
    """What the earlier writer wrote: the parent named by ``unique_id``."""
    reloaded = graph()
    reloaded.load_from_dict(
        [
            {"_type": "Project", "title": "test-project", "unique_id": "P1"},
            {
                "_type": "Item",
                "name": "test-item",
                "_parent_unique_id": "P1",
                "_parent_field": "items",
            },
        ]
    )

    assert _shape(reloaded) == [("Project", ["Item"])]


def test_parents_sharing_an_identifier_value_keep_their_own_children(graph) -> None:
    """Named by a value two parents carry, both children went to one (#740)."""
    saved = graph()
    for item in ("test-item-a", "test-item-b"):
        project = saved.add_entity("Project", {"title": "test-same-title"})
        saved.add_entity("Item", {"name": item}, parent_id=project.id)

    reloaded = graph()
    reloaded.load_from_dict(saved.to_dict())

    assert sorted(
        [child.instance.name for child in root.children]
        for root in reloaded.get_roots()
    ) == [["test-item-a"], ["test-item-b"]]


def _tree(graph: EntityGraph) -> list[str]:
    """Each node as its path of type and label from the root, ids left out."""
    paths: list[str] = []

    def walk(node, prefix: str) -> None:
        path = f"{prefix}/{node.entity_type}:{node.label}[{node.parent_field}]"
        paths.append(path)
        for child in node.children:
            walk(child, path)

    for root in graph.get_roots():
        walk(root, "")
    return sorted(paths)


def test_the_shipped_example_with_shared_identifiers_survives_a_reload() -> None:
    """Several of its Samples and Sources carry the identifier of their study."""
    from tests.builtin_specs import example_dir

    from metaseed.api.client import MetaseedClient

    client = MetaseedClient(profile="isa", version="1.0")
    client.load_yaml(str(example_dir("isa", "1.0") / "metabolomics-study.yaml"))
    reloaded = EntityGraph("isa", "1.0")
    reloaded.load_from_dict(engine_of(client).to_dict())

    assert _tree(reloaded) == _tree(engine_of(client))
