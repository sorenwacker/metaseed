"""An entity saved with its children written inside it loads as all of them (#500).

A saved-dataset file whose ``entities`` held one Investigation with its Studies
and Assays nested in its fields was stored and loaded as that one Investigation.
``dataset validate`` still called it valid, and the SEEK sync pushed the
Investigation alone without an error. See docs/api/client.md, *Load*.
"""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.cli import app
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.seek.sync import sync_dataset_to_seek
from tests.test_seek.test_sync import _FakeSeek

PROFILE, VERSION = "seek-ready-template", "3.0"


def _nested(**root_keys: str) -> dict:
    """An Investigation holding two Studies, one of them holding two Assays."""
    return {
        "_type": "Investigation",
        **root_keys,
        "identifier": "INV1",
        "title": "Nested investigation",
        "studies": [
            {
                "identifier": "STU1",
                "title": "Study one",
                "assays": [
                    {"identifier": "ASY1", "title": "Assay one"},
                    {"identifier": "ASY2", "title": "Assay two"},
                ],
            },
            {"identifier": "STU2", "title": "Study two"},
        ],
    }


def _by_type(entities: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for entity in entities:
        counts[entity["_type"]] = counts.get(entity["_type"], 0) + 1
    return counts


EXPECTED = {"Investigation": 1, "Study": 2, "Assay": 2}


def test_load_makes_every_nested_entity_its_own() -> None:
    client = MetaseedClient(PROFILE, VERSION)

    loaded = client.load({"entities": [_nested()]})

    assert loaded == 5
    flat = client.serialize()["entities"]
    assert _by_type(flat) == EXPECTED
    # The children are entities now, not also copies inside their parent.
    (investigation,) = [e for e in flat if e["_type"] == "Investigation"]
    assert not any(isinstance(s, dict) for s in investigation.get("studies") or [])


def test_the_nested_children_keep_their_parents() -> None:
    client = MetaseedClient(PROFILE, VERSION)
    client.load({"entities": [_nested()]})

    def tree(entity_id: str) -> dict:
        title = client.get_entity(entity_id).data["title"]
        children = client.get_children(entity_id)
        return {title: sorted((tree(c.id) for c in children), key=str)}

    (root,) = client.get_roots()
    assert tree(root.id) == {
        "Nested investigation": sorted(
            [
                {"Study one": [{"Assay one": []}, {"Assay two": []}]},
                {"Study two": []},
            ],
            key=str,
        )
    }


def test_a_nested_study_under_a_stored_investigation_keeps_both_links() -> None:
    """A Study stored flat, naming its parent, with its Assays written inside it."""
    study = _nested()["studies"][0]
    entities = [
        {
            "_type": "Investigation",
            "identifier": "INV1",
            "title": "Stored investigation",
        },
        {"_type": "Study", "_parent_unique_id": "INV1", **study},
    ]
    client = MetaseedClient(PROFILE, VERSION)

    client.load({"entities": entities})

    (root,) = client.get_roots()
    (stored_study,) = client.get_children(root.id)
    assays = client.get_children(stored_study.id)
    assert sorted(client.get_entity(a.id).data["title"] for a in assays) == [
        "Assay one",
        "Assay two",
    ]


def test_an_old_copy_next_to_its_stored_record_stays_one_entity() -> None:
    """The stored record counts; the copy inside the parent adds nothing."""
    entities = [
        {
            "_type": "Investigation",
            "identifier": "INV1",
            "title": "Investigation",
            "studies": [{"identifier": "STU1", "title": "Old title"}],
        },
        {
            "_type": "Study",
            "_parent_unique_id": "INV1",
            "identifier": "STU1",
            "title": "Current title",
        },
    ]
    client = MetaseedClient(PROFILE, VERSION)

    client.load({"entities": entities})

    studies = [e for e in client.serialize()["entities"] if e["_type"] == "Study"]
    assert [s["title"] for s in studies] == ["Current title"]


def test_dataset_import_stores_every_nested_entity(tmp_path: Path) -> None:
    source = tmp_path / "nested.json"
    source.write_text(
        json.dumps({"profile": PROFILE, "version": VERSION, "entities": [_nested()]})
    )

    result = CliRunner().invoke(
        app, ["dataset", "import", "test-nested-import", str(source)]
    )

    assert result.exit_code == 0, result.output
    assert "Wrote 5 entities" in result.output
    stored = FilesystemDatasetRepository().load("test-nested-import")
    assert _by_type(stored.entities) == EXPECTED


def test_the_web_import_loads_every_nested_entity() -> None:
    from metaseed.ui.datasets import import_dataset
    from metaseed.ui.state import AppState

    state = AppState(profile=PROFILE)
    payload = {"profile": PROFILE, "version": VERSION, "entities": [_nested()]}

    result = import_dataset(state, json.dumps(payload))

    assert result["entity_count"] == 5


def test_the_seek_sync_pushes_the_nested_studies_and_assays() -> None:
    client = MetaseedClient(PROFILE, VERSION)
    client.load({"entities": [_nested()]})
    seek = _FakeSeek()

    sync_dataset_to_seek(seek, client, project_id="1")

    pushed = {(kind, call["title"]) for kind, call in seek.calls if "title" in call}
    assert ("investigation", "Nested investigation") in pushed
    assert {"Study one", "Study two"} <= {title for _, title in pushed}
    assert {"Assay one", "Assay two"} <= {title for _, title in pushed}
