"""The command line writes the Excel workbook the interface exports and imports (#665).

`dataset export -f xlsx` refused the format although the capability table listed
Excel under it, and `metaseed example -o out.xlsx` wrote a hand-made MIAPPE-only
workbook that the interface's Import could not read back.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from metaseed.api.client import MetaseedClient
from metaseed.cli import app
from metaseed.examples import example_file, read_example
from metaseed.facade import ProfileFacade
from metaseed.ui.services.import_excel import workbook_to_payload
from tests.builtin_specs import shipped_example_files

runner = CliRunner()


def _read_back(path: Path, profile: str, version: str) -> Counter[str]:
    """The entity types and counts the interface's Import reads from ``path``."""
    payload = workbook_to_payload(
        path.read_bytes(),
        profile=profile,
        version=version,
        facade=ProfileFacade(profile, version),
    )
    return Counter(entity["_type"] for entity in payload["entities"])


def _example_entities(
    example: Path, profile: str, version: str
) -> list[dict[str, Any]]:
    """The example as the flat entity list a saved dataset holds."""
    assert example == example_file(profile, version)
    loaded = read_example(profile, version)
    facade = ProfileFacade(profile, version)
    facade.load_nested(loaded.document, loaded.root_entity)
    return MetaseedClient.from_facade(facade).serialize()["entities"]


def _example_counts(example: Path, profile: str, version: str) -> Counter[str]:
    return Counter(e["_type"] for e in _example_entities(example, profile, version))


def _examples() -> list[Any]:
    return [
        pytest.param(path, id=f"{path.parent.parent.name}-{path.parent.name}")
        for path in shipped_example_files()
        if path.parent.parent.name in ("miappe", "ena")
    ]


@pytest.mark.parametrize("example", _examples())
def test_an_example_is_written_as_the_interface_workbook(
    example: Path, tmp_path: Path
) -> None:
    profile, version = example.parent.parent.name, example.parent.name
    out = tmp_path / "example.xlsx"

    result = runner.invoke(app, ["example", f"{profile}/{version}", "-o", str(out)])

    assert result.exit_code == 0, result.output
    assert _read_back(out, profile, version) == _example_counts(
        example, profile, version
    )


def test_a_dataset_is_exported_as_the_interface_workbook(tmp_path: Path) -> None:
    example = next(
        p
        for p in shipped_example_files()
        if p.parent.parent.name == "miappe" and p.parent.name == "1.2"
    )
    saved = tmp_path / "saved.json"
    saved.write_text(
        json.dumps(
            {
                "profile": "miappe",
                "version": "1.2",
                "entities": _example_entities(example, "miappe", "1.2"),
            }
        )
    )
    imported = runner.invoke(app, ["dataset", "import", "test-workbook", str(saved)])
    assert imported.exit_code == 0, imported.output
    out = tmp_path / "test-workbook.xlsx"

    result = runner.invoke(
        app, ["dataset", "export", "test-workbook", "-f", "xlsx", "-o", str(out)]
    )

    assert result.exit_code == 0, result.output
    assert _read_back(out, "miappe", "1.2") == _example_counts(example, "miappe", "1.2")
