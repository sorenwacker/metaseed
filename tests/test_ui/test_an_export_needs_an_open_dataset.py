"""A dataset's download is refused while no dataset is open.

A page left open while the web interface restarted still showed the toolbar,
and Export Excel downloaded an empty workbook of the default standard, under a
name that matched no dataset. See docs/specification/system-specification.md,
*Downloads in the web interface*.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from metaseed.session.state import AppState
from metaseed.ui.app import create_app


@pytest.mark.parametrize("path", ["/export", "/export/adapter/dcat-jsonld"])
def test_an_export_with_no_dataset_open_is_refused(path: str) -> None:
    client = TestClient(create_app(AppState()))

    response = client.get(path)

    assert response.status_code == 409
    assert response.json()["detail"] == "No dataset is open"
    assert "content-disposition" not in response.headers
