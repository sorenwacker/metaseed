"""Every host runs an export action through one runner, with the stored context.

Review finding 16: ``metaseed dataset export -f dcat-jsonld`` called the
export with the client alone, so the card lacked the title and publisher stored
by ``metaseed dcat set`` that ``dcat show`` and the web interface put on it; and
an export that produced no file was reported as written, exit 0.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from metaseed.cli import app as cli
from metaseed.cli.output import ExitCode
from metaseed.repositories.dataset_repository import DatasetData
from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository

rdflib = pytest.importorskip("rdflib")
rdflib_compare = pytest.importorskip("rdflib.compare")

runner = CliRunner()
NAME = "test-cli-dcat-export"


def _dataset(entities: list[dict[str, object]]) -> str:
    FilesystemDatasetRepository().save(
        NAME, DatasetData(name=NAME, profile="isa", version="1.0", entities=entities)
    )
    return NAME


def test_the_exported_card_carries_the_stored_catalogue_metadata() -> None:
    _dataset([{"_type": "Investigation", "identifier": "I1", "title": "An inv"}])
    stored = runner.invoke(
        cli,
        ["dcat", "set", NAME, "--title", "Stored title", "--publisher", "Example Lab"],
    )
    assert stored.exit_code == 0, stored.output

    result = runner.invoke(cli, ["dataset", "export", NAME, "-f", "dcat-jsonld"])

    assert result.exit_code == 0, result.output
    assert "Stored title" in result.stdout
    assert "Example Lab" in result.stdout
    shown = runner.invoke(cli, ["dcat", "show", NAME])
    # Blank-node labels are minted per run; the graphs are what must agree.
    assert rdflib_compare.isomorphic(
        rdflib.Graph().parse(data=result.stdout, format="json-ld"),
        rdflib.Graph().parse(data=shown.stdout, format="json-ld"),
    )


def test_an_export_that_produces_nothing_writes_nothing_and_says_so(
    tmp_path: Path,
) -> None:
    _dataset([])
    target = tmp_path / "card.jsonld"

    result = runner.invoke(
        cli, ["dataset", "export", NAME, "-f", "dcat-jsonld", "-o", str(target)]
    )

    assert result.exit_code == ExitCode.INPUT_ERROR, result.output
    assert "Wrote" not in result.output
    assert not target.exists()


def test_only_the_adapter_registry_calls_an_action() -> None:
    """A host that calls ``action.resolve()`` itself skips the shared runner.

    ``validate`` actions run through ``run_check`` as exports run through
    ``run_export`` (#825); ``cli/app.py`` once resolved them itself.
    """
    src = Path(__file__).parents[2] / "src" / "metaseed"
    allowed = {src / "adapters.py"}
    callers = sorted(
        str(path.relative_to(src))
        for path in src.rglob("*.py")
        if path not in allowed and re.search(r"\baction\.resolve\(\)", path.read_text())
    )

    assert callers == []
