"""Naming a child in its parent's field respects the field's declared shape.

`nested_fields` includes both LIST and ENTITY (exactly-one-child) fields, and
the applier once treated the target as a list: an ENTITY-typed reference was
rewritten from a scalar into a list, a shape the models never validate (entity
fields are typed Any), and a second child was appended to a field the profile
declares holds exactly one. The client names a child in its parent with
``name_in_parent``; the engine removes the name again on delete (ADR 005).
"""

from __future__ import annotations

from metaseed import MetaseedClient


def _seek_study_with_people(*names: str) -> tuple[MetaseedClient, str]:
    client = MetaseedClient("seek", "1.0")
    inv = client.create_entity("Investigation", {"title": "T"}, skip_validation=True)
    study = client.create_entity(
        "Study", {"title": "S"}, parent_id=inv.id, skip_validation=True
    )
    for name in names:
        person = client.create_entity(
            "Person",
            {"name": name},
            parent_id=study.id,
            parent_field="person_responsible",
            skip_validation=True,
        )
        client.name_in_parent(person.id)
    return client, study.id


def test_an_entity_typed_reference_stays_scalar() -> None:
    client, study_id = _seek_study_with_people("Dr. One")

    assert isinstance(client.get_entity(study_id).data["person_responsible"], str)


def test_a_second_child_does_not_stack_onto_an_exactly_one_field() -> None:
    client, study_id = _seek_study_with_people("Dr. One")
    named = client.get_entity(study_id).data["person_responsible"]

    second = client.create_entity(
        "Person",
        {"name": "Dr. Two"},
        parent_id=study_id,
        parent_field="person_responsible",
        skip_validation=True,
    )
    client.name_in_parent(second.id)

    assert client.get_entity(study_id).data["person_responsible"] == named


def test_a_list_typed_reference_appends_and_names_the_field() -> None:
    client = MetaseedClient("miappe", "1.1")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    fields = []
    for uid in ("S1", "S2"):
        study = client.create_entity(
            "Study", {"unique_id": uid, "title": uid}, parent_id=inv.id
        )
        fields.append(client.name_in_parent(study.id))

    assert fields == ["studies", "studies"]
    assert client.get_entity(inv.id).data["studies"] == ["S1", "S2"]


def test_a_root_record_has_no_parent_to_be_named_in() -> None:
    client = MetaseedClient("miappe", "1.1")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})

    assert client.name_in_parent(inv.id) is None


class TestDeleteRemovesTheParentReference:
    """create writes the child into the parent's reference field; delete must
    take it back out, or exports and reloads carry a dangling reference."""

    def test_the_memory_path_cleans_up_on_delete(self) -> None:
        from metaseed.repositories.memory import MemoryEntityRepository
        from metaseed.session.state import AppState

        repo = MemoryEntityRepository(AppState(profile="miappe", version="1.1"))
        root = repo.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
        child = repo.create_entity(
            "Study", {"unique_id": "STU-1", "title": "S"}, parent_id=root.id
        )
        assert "STU-1" in (repo.get_entity(root.id).data.get("studies") or [])

        assert repo.delete_entity(child.id)

        refs = repo.get_entity(root.id).data.get("studies") or []
        assert "STU-1" not in refs
