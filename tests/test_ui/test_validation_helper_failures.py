"""A child that fails for ANY reason stays in the form with an error.

The generic `except Exception` branches in `_update_existing_child` and
`_create_new_child` only logged a warning — unlike the ValidationError
branch they neither recorded an error nor kept the failed item, so the
rebuilt form silently dropped what the user typed and the caller showed
"Saved" over truncated data.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from metaseed.ui.helpers.validation import (
    ValidationResult,
    _create_new_child,
    _update_existing_child,
)


def test_a_non_validation_failure_is_reported_on_create() -> None:
    result = ValidationResult()
    item = {"name": "typed by the user"}
    state = MagicMock()
    state.add_node.side_effect = TypeError("boom")

    _create_new_child(
        state=state,
        child_type="Sample",
        cleaned={"name": "typed by the user"},
        node_id="n1",
        field_name="samples",
        item=item,
        result=result,
        parent_field="samples",
    )

    assert result.has_errors()
    assert result.failed_items.get("samples") == [item]


def test_a_non_validation_failure_is_reported_on_update() -> None:
    result = ValidationResult()
    item = {"name": "edited by the user"}
    state = MagicMock()
    state.update_node.side_effect = AttributeError("store broke")

    _update_existing_child(
        state=state,
        existing_node=MagicMock(id="n2"),
        child_type="Sample",
        cleaned={"name": "edited by the user"},
        field_name="samples",
        item=item,
        result=result,
    )

    assert result.has_errors()
    assert result.failed_items.get("samples") == [item]
