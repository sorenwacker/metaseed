"""A session's MCP context is built in one place (#834, review R084).

``set_mcp_state``, the standalone default and the web interface each built an
``MCPContext`` with its own copy of the entity-service closure, and the copies
had already differed on when the auto-save callback was bound.
"""

from __future__ import annotations

import ast
from pathlib import Path

_SRC = Path(__file__).resolve().parents[2] / "src" / "metaseed"
_BUILDER = _SRC / "agent" / "mcp" / "context.py"


def test_only_the_builder_constructs_a_context() -> None:
    constructing = sorted(
        f"{path.relative_to(_SRC)}:{node.lineno}"
        for path in _SRC.rglob("*.py")
        if path != _BUILDER
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "MCPContext"
    )
    assert constructing == []


def test_an_edit_saves_through_the_session_s_own_factory(tmp_path) -> None:
    from metaseed.agent.mcp.context import session_context
    from metaseed.repositories.filesystem_dataset import FilesystemDatasetRepository
    from metaseed.session.dataset_manager import DatasetManagerFactory

    heard: list[dict] = []
    factory = DatasetManagerFactory(
        sync_repo=FilesystemDatasetRepository(tmp_path),
        notifier=lambda **event: heard.append(event),
    )
    context = session_context(dataset_factory=factory)
    context.state.dataset_name = "test-one-builder"

    context.get_entity_service().create_entity(
        "Investigation", {"unique_id": "INV-1", "title": "Drought"}
    )

    assert (tmp_path / "test-one-builder.json").exists()
    assert heard and heard[-1]["dataset"] == "test-one-builder"
