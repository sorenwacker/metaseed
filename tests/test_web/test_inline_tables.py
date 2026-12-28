"""The inline tables are metaseed's; their rows come from the host (ADR 013, hub #397).

metaseed's editor and metaseed-hub each built the context of a record's tables
under Related Entities, and the two had drifted: the hub greyed out the column
naming the parent where metaseed hid it, took that column by its name where
metaseed takes it by what it references, and built tables metaseed's builder
did not (plain values, an unknown item type). metaseed's notes left out the
profile's rules for a profile loaded by name. One builder now takes the rows
from the host.
"""

from __future__ import annotations

from typing import Any

from metaseed.api import MetaseedClient
from metaseed.session.state import TreeNode
from metaseed.specs.schema import ProfileSpec
from metaseed.web.tables import (
    build_inline_tables,
    field_notes,
    inline_table,
    parent_reference_values,
    stored_rows,
    table_columns,
    table_rows,
    values_table,
)


def _profile() -> MetaseedClient:
    """A Project holding Samples, one Site, plain keywords, and a field of no known type."""
    spec: dict[str, Any] = {
        "version": "1.0",
        "name": "test-tables",
        "root_entity": "Project",
        "entities": {
            "Project": {
                "fields": [
                    {
                        "name": "code",
                        "type": "string",
                        "required": True,
                        "example": "P1",
                    },
                    {"name": "samples", "type": "list", "items": "Sample"},
                    {"name": "site", "type": "entity", "items": "Site"},
                    {"name": "keywords", "type": "list", "items": "string"},
                    {"name": "gadgets", "type": "list", "items": "Gadget"},
                ]
            },
            "Sample": {
                "fields": [
                    {"name": "name", "type": "string", "example": "S1"},
                    {
                        "name": "label",
                        "type": "string",
                        "required": True,
                        "example": "x",
                    },
                    {
                        "name": "project_ref",
                        "type": "string",
                        "example": "P1",
                        "reference": "Project.code",
                    },
                    {"name": "kind", "type": "string", "example": "a"},
                ]
            },
            "Site": {
                "fields": [{"name": "town", "type": "string", "example": "Delft"}]
            },
        },
        "validation_rules": [
            {
                "name": "kind_values",
                "field": "kind",
                "applies_to": ["Sample"],
                "enum": ["a", "b"],
            },
        ],
    }
    return MetaseedClient.from_spec(ProfileSpec(**spec))


def test_the_rows_are_the_hosts() -> None:
    tables = build_inline_tables(
        _profile(), "Project", {"samples": table_rows([{"name": "S1"}])}
    )

    assert list(tables) == ["samples"]
    assert tables["samples"]["rows"] == [{"name": "S1", "_idx": 0}]


def test_required_columns_come_first() -> None:
    assert table_columns(_profile(), "Sample", "Project")["columns"] == [
        "label",
        "name",
        "project_ref",
        "kind",
    ]


def test_the_column_naming_the_parent_is_kept_and_named_by_its_reference() -> None:
    """``project_ref`` is not called ``project_id``; its reference says what it names."""
    columns = table_columns(_profile(), "Sample", "Project")

    assert "project_ref" in columns["columns"]
    assert columns["parent_id_fields"] == {"project_ref": "code"}


def test_a_rules_enum_is_a_columns_allowed_values() -> None:
    assert table_columns(_profile(), "Sample", "Project")["column_allowed"] == {
        "kind": ["a", "b"]
    }


def test_a_list_of_plain_values_is_a_values_table() -> None:
    table = inline_table(_profile(), "Project", "keywords", table_rows(["dry", "wet"]))

    assert table["kind"] == "values"
    assert table["columns"] == ["value"]
    assert table["column_types"] == {"value": "string"}
    assert [row["value"] for row in table["rows"]] == ["dry", "wet"]


def test_a_values_table_has_every_key_an_entity_table_has() -> None:
    """A template reads the same keys from either."""
    entities = inline_table(_profile(), "Project", "samples", [])

    assert set(values_table("keywords", "string", [])) == set(entities)


def test_a_single_entity_table_says_so() -> None:
    table = inline_table(_profile(), "Project", "site", [])

    assert table["single"] is True
    assert table["kind"] == "entities"


def test_an_item_type_the_profile_does_not_define_is_reported() -> None:
    table = inline_table(_profile(), "Project", "gadgets", [])

    assert table["error"] == "Unknown entity type: Gadget"
    assert table["columns"] == []


def test_stored_rows_carry_their_node_ids() -> None:
    parent = TreeNode(
        id="p1", entity_type="Project", data={}, label="P1", parent_id=None
    )
    parent.children = [
        TreeNode(
            id="s1",
            entity_type="Sample",
            data={"label": "x", "name": "S1"},
            label="S1",
            parent_id="p1",
            parent_field="samples",
        ),
        TreeNode(
            id="t1",
            entity_type="Site",
            data={"town": "Delft"},
            label="Delft",
            parent_id="p1",
            parent_field="site",
        ),
    ]

    assert stored_rows(parent, "samples", "Sample") == [
        {"label": "x", "name": "S1", "_idx": 0, "_node_id": "s1"}
    ]


def test_a_new_row_takes_the_parents_value_for_its_reference() -> None:
    values = parent_reference_values(_profile(), "Project", {"code": "P1"}, "Sample")

    assert values == {"project_ref": "P1"}


def test_a_note_lists_the_rules_of_a_profile_loaded_by_name() -> None:
    """MIAPPE is loaded by name; its rules still reach the note."""
    note = field_notes(MetaseedClient("miappe"), "Investigation")["unique_id"]

    assert "Rules: Unique IDs must contain no whitespace" in note


def test_a_records_tables_copy_the_profile_once(monkeypatch) -> None:
    """``profile_spec`` is a fresh copy on each read, about 12 ms for MIAPPE.

    Read for each table's notes, it made opening a nested MIAPPE Study row
    three times slower than reading the engine's spec had (ten tables, ten
    copies).
    """
    client = MetaseedClient("miappe", "1.2")
    copies = []
    read = MetaseedClient.profile_spec.fget

    def counted(self):
        copies.append(1)
        return read(self)

    monkeypatch.setattr(MetaseedClient, "profile_spec", property(counted))
    fields = client.get_entity_schema("Study").nested_fields

    build_inline_tables(client, "Study", {field: [] for field in fields})

    assert len(fields) > 1
    assert len(copies) == 1
