"""`metaseed dataset import-record` saves the record an adapter fetches (#682).

Every importer returns a ``MetaseedClient``. The command read the result as a
list of entities, so it failed with a traceback for every importer, and no
test ran it.
"""

from __future__ import annotations

from unittest.mock import patch

from typer.testing import CliRunner

from metaseed.api.client import MetaseedClient
from metaseed.cli import app
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository

runner = CliRunner()
IMPORTER = "metaseed.pride.import_accession"


def _project(accession: str, **_kwargs: object) -> MetaseedClient:
    client = MetaseedClient("pride", "1.0")
    client.create_entity(
        "Dataset",
        {"accession": accession, "title": "test-hela: a time course"},
        skip_validation=True,
    )
    return client


def _nothing(_accession: str, **_kwargs: object) -> MetaseedClient:
    return MetaseedClient("pride", "1.0")


def _import(name: str) -> object:
    return runner.invoke(
        app, ["dataset", "import-record", name, "PXD000001", "--profile", "pride"]
    )


def test_the_record_is_saved_as_the_dataset() -> None:
    with patch(IMPORTER, _project):
        result = _import("test-imported")

    assert result.exit_code == 0, (result.output, result.exception)
    stored = FilesystemDatasetRepository().load("test-imported")
    assert (stored.profile, stored.version) == ("pride", "1.0")
    assert [(e["_type"], e["accession"]) for e in stored.entities] == [
        ("Dataset", "PXD000001")
    ]


def test_a_record_holding_nothing_writes_nothing() -> None:
    with patch(IMPORTER, _nothing):
        result = _import("test-empty")

    assert result.exit_code != 0
    assert "returned no pride metadata" in result.output
    assert not FilesystemDatasetRepository().exists("test-empty")
