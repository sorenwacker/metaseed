"""The client reports a dataset's links, so a host need not reach its engine (ADR 008).

The CLI's ``datasets links`` read ``client._graph`` to build the report the MCP
tool ``validate_relationships`` prints.
"""

from __future__ import annotations

from metaseed import MetaseedClient


def test_an_entity_left_at_the_top_is_reported_unplaced() -> None:
    """A Study naming no Investigation there is is left at the top."""
    client = MetaseedClient("miappe", "1.2")
    client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    client.create_entity(
        "Study",
        {"unique_id": "STU-1", "investigation_id": "INV-OTHER", "title": "S"},
        skip_validation=True,
    )

    report = client.link_report()

    assert [entry["type"] for entry in report.unplaced] == ["Study"]
    assert report.to_dict()["linked"] is False


def test_a_placed_dataset_is_linked() -> None:
    client = MetaseedClient("miappe", "1.2")
    inv = client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})
    client.create_entity(
        "Study",
        {"unique_id": "STU-1", "investigation_id": "INV-1", "title": "S"},
        parent_id=inv.id,
        skip_validation=True,
    )

    assert client.link_report().to_dict()["linked"] is True
