"""The toolbar upgrades the open dataset to a newer version of its profile (261231).

See docs/specification/system-specification.md, *Upgrading a dataset to a
newer version*; the upgrade itself is tests/test_upgrade.py's.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.session.state import AppState
from metaseed.ui.app import create_app
from tests.test_upgrade import dataset, install

NAME = "test-trial-upgrade"


def _opened(tmp_path: Path, monkeypatch, versions: tuple[str, ...]) -> TestClient:
    install(tmp_path, monkeypatch, versions)
    FilesystemDatasetRepository().save(NAME, dataset())
    client = TestClient(create_app(AppState()), follow_redirects=True)
    assert client.get(f"/dataset/{NAME}/edit").status_code == 200
    return client


def _text(page: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def test_the_toolbar_offers_the_newest_version(tmp_path: Path, monkeypatch) -> None:
    page = _opened(tmp_path, monkeypatch, ("1.0", "2.0")).get(f"/dataset/{NAME}/edit")

    assert 'data-testid="btn-upgrade"' in page.text
    assert "Upgrade to v2.0" in _text(page.text)


def test_the_dialog_says_what_the_upgrade_changes(tmp_path: Path, monkeypatch) -> None:
    dialog = _opened(tmp_path, monkeypatch, ("1.0", "2.0")).get(
        f"/dataset/{NAME}/upgrade"
    )

    text = _text(dialog.text)
    assert "Trial note: 1 value" in text
    assert "Plot soil: 2 values" in text
    assert "1 record will not pass the checks of Test trial 2.0" in text
    assert 'data-testid="btn-upgrade-confirm"' in dialog.text


def test_upgrade_saves_the_dataset_on_the_newer_version(
    tmp_path: Path, monkeypatch
) -> None:
    client = _opened(tmp_path, monkeypatch, ("1.0", "2.0"))

    answer = client.post(f"/dataset/{NAME}/upgrade", data={"to": "2.0"})

    assert "Upgraded test-trial-upgrade to Test trial 2.0" in answer.text
    assert answer.headers["HX-Trigger"] == "refreshPage"
    stored = FilesystemDatasetRepository().load(NAME)
    assert stored.version == "2.0"
    assert all("soil" not in e for e in stored.entities)
    page = client.get(f"/dataset/{NAME}/edit").text
    assert "Test trial 2.0 - " in _text(page)
    assert 'data-testid="btn-upgrade"' not in page


def test_records_the_newer_version_lacks_block_the_upgrade(
    tmp_path: Path, monkeypatch
) -> None:
    client = _opened(tmp_path, monkeypatch, ("1.0", "2.0", "3.0"))

    dialog = client.get(f"/dataset/{NAME}/upgrade").text
    refused = client.post(f"/dataset/{NAME}/upgrade", data={"to": "3.0"})

    assert "2 Plot records: version 3.0 has no Plot" in _text(dialog)
    assert 'data-testid="btn-upgrade-confirm"' not in dialog
    assert "Not upgraded" in refused.text
    assert FilesystemDatasetRepository().load(NAME).version == "1.0"
