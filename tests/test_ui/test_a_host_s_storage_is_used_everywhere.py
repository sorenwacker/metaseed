"""The storage a host composes the app with is the storage every path uses (#695).

``create_app(dataset_factory=...)`` put the host's factory on the app, but the
helpers in ``metaseed.ui.datasets`` found theirs in a context variable a request
never saw, and made a default one when it was empty. An import, a loaded example
and the dataset list went to the default directory while edits went to the
host's repository.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

from fastapi.testclient import TestClient

from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
from metaseed.ui.app import create_app
from metaseed.ui.dataset_manager import DatasetManagerFactory
from metaseed.ui.state import AppState

ROOT = Path(__file__).resolve().parents[2]

_A_DATASET_FILE = {
    "profile": "miappe",
    "version": "1.2",
    "entities": [
        {
            "_type": "Investigation",
            "unique_id": "test-INV-1",
            "title": "test-investigation",
        }
    ],
}


def test_an_upload_is_saved_in_the_host_s_repository(tmp_path: Path) -> None:
    repository = FilesystemDatasetRepository(tmp_path / "host")
    app = create_app(
        state=AppState(), dataset_factory=DatasetManagerFactory(sync_repo=repository)
    )

    with TestClient(app) as client:
        response = client.post(
            "/import",
            files={"file": ("test-upload.json", json.dumps(_A_DATASET_FILE))},
            headers={"HX-Request": "true"},
        )

    assert response.status_code == 200, response.text
    assert [d.name for d in repository.list()] == ["test-upload"]


#: The context variables the code may declare, each with why it is one.
_ALLOWED_CONTEXT_VARIABLES = {
    # The MCP session bound for the current scope: an MCP server dispatches each
    # tool from its own task, and a caller's session must not leak into another's.
    "src/metaseed/agent/mcp/context.py",
    # The term router and ontology service: looked up the same way, and to be
    # passed in instead by the next change in this series.
    "src/metaseed/services/terms.py",
    "src/metaseed/services/ontology.py",
}


def _modules_declaring_a_context_variable() -> set[str]:
    files = list((ROOT / "src" / "metaseed").rglob("*.py")) + list(
        (ROOT / "packages").glob("*/src/**/*.py")
    )
    return {
        str(path.relative_to(ROOT))
        for path in files
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and ast.unparse(node.func).endswith("ContextVar")
    }


def test_no_module_finds_its_collaborator_in_a_context_variable() -> None:
    assert _modules_declaring_a_context_variable() <= _ALLOWED_CONTEXT_VARIABLES
