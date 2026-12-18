"""One AppState operation puts a dataset into the session (#693).

Six paths set the session's fields themselves, each a different subset. An
import from a repository adopted the record's facade but kept the previous
dataset's catalogue card, table rows not yet saved and nested-edit chain, so
the dataset it saved carried another dataset's card.
"""

from __future__ import annotations

import ast
from pathlib import Path
from unittest.mock import patch

from metaseed.api.client import MetaseedClient
from metaseed.repositories.dataset_repository import CatalogMetadata
from metaseed.session.datasets import import_from_source
from metaseed.session.state import AppState, NestedEditContext

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "metaseed"
PACKAGES = ROOT / "packages"


def _every_adapter(_key: str) -> bool:
    """An enable switch with every installed adapter on."""
    return True


def _record(accession: str, **_kwargs: object) -> MetaseedClient:
    client = MetaseedClient("pride", "1.0")
    client.create_entity(
        "Dataset",
        {"accession": accession, "title": "test-record"},
        skip_validation=True,
    )
    return client


def _a_dataset_left_open() -> AppState:
    state = AppState(profile="miappe", version="1.2")
    state.add_node(
        "Investigation", {"unique_id": "INV-1", "title": "Before"}, skip_validation=True
    )
    state.catalog_metadata = CatalogMetadata(title="test-card of the dataset before")
    state.current_nested_items = {"studies": [{"unique_id": "row not yet saved"}]}
    state.nested_edit_stack = [
        NestedEditContext(
            field_name="studies",
            row_idx=0,
            entity_type="Study",
            parent_entity_type="Investigation",
        )
    ]
    state.unplaced = ["Thing (unknown type)"]
    return state


def test_an_import_leaves_nothing_of_the_dataset_before() -> None:
    state = _a_dataset_left_open()

    with patch("metaseed.pride.import_accession", _record):
        import_from_source(state, "pride", "PXD000001", _every_adapter)

    assert (
        state.profile,
        state.catalog_metadata,
        state.current_nested_items,
        state.nested_edit_stack,
        state.unplaced,
        [n.entity_type for n in state.nodes_by_id.values()],
    ) == ("pride", None, {}, [], [], ["Dataset"])


#: The session's dataset fields; only AppState sets them.
_DATASET_FIELDS = {"profile", "version", "facade", "unplaced"}


def _targets(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.Assign):
        return node.targets
    if isinstance(node, ast.AnnAssign | ast.AugAssign):
        return [node.target]
    return []


def _sets_a_dataset_field(target: ast.expr) -> bool:
    return (
        isinstance(target, ast.Attribute)
        and target.attr in _DATASET_FIELDS
        and ast.unparse(target.value) in {"state", "self._state", "app_state"}
    )


def _assignments_outside_state() -> list[str]:
    files = list(SRC.rglob("*.py")) + list(PACKAGES.glob("*/src/**/*.py"))
    return [
        f"{path.relative_to(ROOT)}:{node.lineno}"
        for path in files
        if path != SRC / "ui" / "state.py"
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if any(_sets_a_dataset_field(target) for target in _targets(node))
    ]


def test_only_app_state_sets_the_session_s_dataset() -> None:
    assert _assignments_outside_state() == []
