"""An import names each reference to a record the dataset does not hold.

A workbook row whose reference named no record (a sample's ``Input`` naming a
source no row has) imported with *Imported N entities*; only **Validate**
reported it afterwards. The import now lists each such reference, with the
record and the field, and answers with a warning. It still saves the records.
See docs/specification/system-specification.md, *Validation*.
"""

from __future__ import annotations

import json
import os
from html import unescape
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from metaseed import MetaseedClient
from metaseed.cli.app import app as cli
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.state import AppState
from metaseed.ui.app import create_app

_NAMED = "ObservationUnit OU-1, Biological material id: Reference not found: "
_MISSING = "BiologicalMaterial.unique_id 'BM-404'"


def _file(biological_material_id: str) -> str:
    """A MIAPPE dataset whose observation unit names a biological material."""
    client = MetaseedClient("miappe", "1.2")
    investigation = client.create_entity(
        "Investigation", {"unique_id": "INV-1", "title": "Trial"}, skip_validation=True
    )
    study = client.create_entity(
        "Study",
        {"unique_id": "STU-1", "title": "Field study"},
        parent_id=investigation.id,
        skip_validation=True,
    )
    client.create_entity(
        "BiologicalMaterial",
        {"unique_id": "BM-1", "organism": "Hordeum vulgare"},
        parent_id=study.id,
        skip_validation=True,
    )
    client.create_entity(
        "ObservationUnit",
        {"unique_id": "OU-1", "biological_material_id": biological_material_id},
        parent_id=study.id,
        skip_validation=True,
    )
    return json.dumps(
        {"profile": "miappe", "version": "1.2", **client.serialize()},
    )


def _open(name: str) -> TestClient:
    path = Path(os.environ["METASEED_DATASETS_DIR"]) / f"{name}.json"
    path.write_text(
        json.dumps(
            {
                "name": name,
                "profile": "miappe",
                "version": "1.2",
                "entities": [
                    {"_type": "Investigation", "unique_id": "INV-0", "title": "Kept"}
                ],
            }
        )
    )
    state = AppState()
    client = TestClient(create_app(state))
    client.get(f"/dataset/{name}/edit")
    assert state.dataset_name == name
    return client


def _observation_units(name: str) -> list[str]:
    data = FilesystemDatasetRepository().load(name)
    return [e["unique_id"] for e in data.entities if e["_type"] == "ObservationUnit"]


def test_the_toolbar_import_warns_of_a_reference_to_no_record() -> None:
    client = _open("test-dangling")

    response = client.post(
        "/dataset/test-dangling/import",
        files={"file": ("data.json", _file("BM-404"), "application/json")},
    )

    assert "notification-warning" in response.text, response.text
    assert "1 reference names no record: " + _NAMED + _MISSING in unescape(
        response.text
    )
    assert _observation_units("test-dangling") == ["OU-1"]


def test_the_toolbar_import_of_resolved_references_succeeds() -> None:
    client = _open("test-resolved")

    response = client.post(
        "/dataset/test-resolved/import",
        files={"file": ("data.json", _file("BM-1"), "application/json")},
    )

    assert "notification-success" in response.text, response.text


def test_the_list_import_warns_of_a_reference_to_no_record() -> None:
    client = TestClient(create_app(AppState()))

    response = client.post(
        "/import",
        files={"file": ("test-listed.json", _file("BM-404"), "application/json")},
    )

    assert "notification-warning" in response.text, response.text
    assert _NAMED + _MISSING in unescape(response.text)
    assert _observation_units("test-listed") == ["OU-1"]


def test_the_cli_import_names_a_reference_to_no_record(tmp_path: Path) -> None:
    source = tmp_path / "data.json"
    source.write_text(_file("BM-404"))

    result = CliRunner().invoke(cli, ["dataset", "import", "test-cli", str(source)])

    assert result.exit_code == 0, result.output
    assert _NAMED + _MISSING in result.output
    assert _observation_units("test-cli") == ["OU-1"]
