"""The client gives a host the graph's legend types and an export's name (#791, R097).

Both lived in the web interface's session services, which take an ``AppState``,
so metaseed-hub, which holds a facade, kept a copy of each. The client is what
both applications hold; the session services, and the hub's copies, read it.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from metaseed import MetaseedClient

SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"


def test_the_graph_lists_every_entity_type_for_the_legend() -> None:
    client = MetaseedClient("miappe", "1.2")
    client.create_entity("Investigation", {"unique_id": "INV-1", "title": "T"})

    graph = client.to_graph()

    assert graph["entity_types"] == list(client.profile_spec.entities)
    assert len(graph["nodes"]) == 1


def test_an_export_is_named_by_date_profile_version_and_root() -> None:
    client = MetaseedClient("miappe", "1.2")
    client.create_entity("Investigation", {"unique_id": "urn:inv/1", "title": "T"})

    name = client.export_filename("xlsx")

    today = datetime.now(UTC).strftime("%y%m%d")
    assert name == f"{today}-miappe-1-2-urn-inv-1.xlsx"


def test_the_root_is_named_by_its_profile_s_identifier_field() -> None:
    """The name took a field called ``unique_id`` whatever the profile, so a
    Darwin Core occurrence, keyed on ``occurrenceID``, and an ISA
    investigation, keyed on ``identifier``, were both named ``export`` (#397)."""
    occurrence = MetaseedClient("darwin-core", "1.0")
    occurrence.create_entity(
        "Occurrence", {"occurrenceID": "urn:occ:7", "basisOfRecord": "HumanObservation"}
    )
    investigation = MetaseedClient("isa", "1.0")
    investigation.create_entity("Investigation", {"identifier": "INV-9", "title": "T"})

    assert occurrence.export_filename("xlsx").endswith("-urn-occ-7.xlsx")
    assert investigation.export_filename("xlsx").endswith("-INV-9.xlsx")


def test_a_dataset_without_a_root_identifier_is_named_export() -> None:
    client = MetaseedClient("miappe", "1.2")

    assert re.fullmatch(
        r"\d{6}-miappe-1-2-export\.yaml", client.export_filename("yaml")
    )


def test_a_long_root_identifier_is_cut_to_thirty_characters() -> None:
    client = MetaseedClient("miappe", "1.2")
    client.create_entity("Investigation", {"unique_id": "I" * 40, "title": "T"})

    assert client.export_filename("xlsx").endswith(f"-{'I' * 30}.xlsx")


def test_the_web_interface_has_no_copy_of_either() -> None:
    """The legend list and the name are built in one place each."""
    sources = {
        path.relative_to(SRC).as_posix(): path.read_text(encoding="utf-8")
        for path in SRC.rglob("*.py")
    }

    legend = [p for p, text in sources.items() if '["entity_types"] =' in text]
    dated = [p for p, text in sources.items() if 'strftime("%y%m%d")' in text]

    assert legend == [], f"the graph's legend list is set outside the engine: {legend}"
    assert dated == ["api/client.py"], f"an export name is built in {dated}"
