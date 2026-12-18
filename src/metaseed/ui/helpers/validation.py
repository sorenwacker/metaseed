"""Validation helpers for entity update operations.

Contains the ValidationResult dataclass and helper functions for processing
reference-linked children during entity updates.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from metaseed.engine.linking import holds_exactly_one
from metaseed.forms import row_values

if TYPE_CHECKING:
    from metaseed.facade import ProfileFacade
    from metaseed.session.dataset_manager import DatasetManager
    from metaseed.session.state import AppState

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Tracks validation errors and failed items during entity updates.

    Used to collect validation errors from child entity processing and
    preserve failed items so users can fix them.

    Attributes:
        errors: List of human-readable error messages.
        failed_items: Dict mapping field names to lists of items that failed validation.
    """

    errors: list[str] = field(default_factory=list)
    failed_items: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def add_error(self, entity_type: str, message: str) -> None:
        """Add a validation error message.

        Args:
            entity_type: The entity type that had the error.
            message: Human-readable error message.
        """
        self.errors.append(f"{entity_type}: {message}")

    def add_failed_item(self, field_name: str, item: dict[str, Any]) -> None:
        """Add a failed item to be preserved for user correction.

        Args:
            field_name: The field name (e.g., "files") containing the item.
            item: The item dict that failed validation.
        """
        if field_name not in self.failed_items:
            self.failed_items[field_name] = []
        self.failed_items[field_name].append(item)

    def has_errors(self) -> bool:
        """Check if any validation errors occurred.

        Returns:
            True if there are validation errors, False otherwise.
        """
        return len(self.errors) > 0


def _format_validation_error(_entity_type: str, error: ValidationError) -> str:
    """Format a Pydantic ValidationError into a human-readable message.

    Args:
        _entity_type: The entity type that had the error (reserved for future use).
        error: The Pydantic ValidationError.

    Returns:
        Human-readable error message.
    """
    errors = error.errors()
    err: Mapping[str, Any] = errors[0] if errors else {}
    err_type = err.get("type", "")

    if err_type == "missing":
        missing = [str(e["loc"][0]) for e in error.errors() if e["type"] == "missing"]
        return f"Missing required: {', '.join(missing)}"
    if err_type == "extra_forbidden":
        extra = [
            str(e["loc"][0]) for e in error.errors() if e["type"] == "extra_forbidden"
        ]
        return f"Unknown fields: {', '.join(extra)}"
    return str(err.get("msg", str(error)))


def _find_existing_child_node(
    state: AppState,
    child_type: str,
    item_id: str | None,
    parent_id: str,
) -> Any | None:
    """Find the open record's stored child that a table row edits.

    Only the open record's own children are candidates. A new row carries no
    record id, and searching the whole dataset by identifier matched a record
    under another parent and overwrote it (#670).

    Args:
        state: Application state containing nodes.
        child_type: The child entity type.
        item_id: The item's node_id, alias, or unique_id.
        parent_id: ID of the open record whose rows are being saved.

    Returns:
        The existing TreeNode if found, None otherwise.
    """
    if not item_id:
        return None

    children = [
        node
        for node in state.nodes_by_id.values()
        if node.parent_id == parent_id and node.entity_type == child_type
    ]
    for node in children:
        if node.id == item_id:
            return node
    for node in children:
        node_data = node.instance.model_dump() if node.instance else {}
        if node_data.get("alias") == item_id or node_data.get("unique_id") == item_id:
            return node

    return None


def _clean_item_for_child_entity(
    item: dict[str, Any],
    child_helper: Any,
    parent_ref_field: str | None,
    parent_identifier: str | None,
) -> dict[str, Any]:
    """Clean and prepare an item dict for creating/updating a child entity.

    Args:
        item: The raw item dict from the form.
        child_helper: The child entity's helper.
        parent_ref_field: Field name that references the parent.
        parent_identifier: Parent's identifier value.

    Returns:
        Cleaned dict with only valid fields and parent reference set.
    """
    valid_fields = set(child_helper.all_fields)
    cleaned = {k: v for k, v in row_values(item).items() if k in valid_fields}

    if parent_ref_field and parent_identifier:
        cleaned[parent_ref_field] = parent_identifier

    return cleaned


def materialize_nested_children(
    state: AppState,
    facade: ProfileFacade,
    node_id: str,
    entity_type: str,
    parent_identifier: str | None,
) -> ValidationResult:
    """Materialize nested items as standalone child entity nodes.

    Renamed from ``process_reference_linked_children``: it handles every
    nested field, reference-linked or not, and the old name promised a
    restriction the code does not have.

    Items edited in an inline table (e.g. a File row under a Run) live in
    ``current_nested_items``. Each one is created or updated as a child node so
    the tree, exports, and the MCP all see the same standalone entities. This
    covers both spec-defined nested fields (``Run.files``) and reference-linked
    children, since both resolve to a child entity type for the field. The rows
    of a nested field the record does not own (an ISA Study's
    ``unit_categories``) are values embedded in the record and are stored there
    (#676).

    Args:
        state: Application state containing nodes and nested items.
        facade: Profile facade for entity helpers.
        node_id: ID of the parent node being updated.
        entity_type: Parent entity type (e.g., "Run").
        parent_identifier: Parent's alias or unique_id.

    Returns:
        ValidationResult with any errors and failed items.
    """
    result = ValidationResult()
    _store_rows(
        state,
        facade,
        node_id,
        entity_type,
        parent_identifier,
        state.current_nested_items,
        result,
        own_rows=False,
    )
    return result


def store_rows_under(
    state: AppState,
    facade: ProfileFacade,
    node_id: str,
    rows_by_field: dict[str, list[Any]],
) -> ValidationResult:
    """Store rows added in a nested form as records under ``node_id``, at every depth.

    For the rows of the nested forms (``NestedEditContext.nested_items``), which
    are rows added in this session: a row's own rows in a table of a field it
    owns become records under the record the row becomes. Folded into the
    row's data instead, a new ObservationUnit row in a Study row reached the
    Study model with its blank cells, the Study was refused, and the unit was
    never stored (#844). The rows of a stored record are not read this way:
    they carry the copies of its children the record holds in its data, and
    those stay where they are.

    Args:
        state: Application state.
        facade: Profile facade.
        node_id: The record the rows belong under.
        rows_by_field: The rows by field name.

    Returns:
        The rows that could not be stored and why.
    """
    node = state.nodes_by_id[node_id]
    data = node.instance.model_dump() if node.instance else {}
    result = ValidationResult()
    _store_rows(
        state,
        facade,
        node_id,
        node.entity_type,
        data.get("alias") or data.get("unique_id"),
        rows_by_field,
        result,
        own_rows=True,
    )
    return result


def _store_rows(
    state: AppState,
    facade: ProfileFacade,
    node_id: str,
    entity_type: str,
    parent_identifier: str | None,
    rows_by_field: dict[str, list[Any]],
    result: ValidationResult,
    *,
    own_rows: bool,
) -> None:
    """Store ``rows_by_field`` as the records under ``node_id``.

    With ``own_rows``, a row's own rows in a table of a field it owns are stored
    under the record the row becomes, at any depth (see `store_rows_under`).
    """
    from .table_helpers import infer_entity_type_from_field

    parent_helper = facade.get_helper(entity_type)
    embedded = (
        set(parent_helper.nested_fields) - set(parent_helper.child_fields)
        if parent_helper
        else set()
    )

    for field_name, items in rows_by_field.items():
        child_type = infer_entity_type_from_field(facade, entity_type, field_name)
        if not child_type:
            continue

        child_helper = facade.get_helper(child_type)
        if not child_helper:
            continue

        if field_name in embedded:
            _store_embedded_rows(
                state, parent_helper, node_id, field_name, items, child_helper, result
            )
            continue

        # Find the reference field that points back to parent
        parent_ref_field = None
        for ref_field, (target_type, _) in child_helper.reference_fields.items():
            if target_type == entity_type:
                parent_ref_field = ref_field
                break

        _process_child_items(
            state=state,
            facade=facade,
            items=items,
            child_type=child_type,
            child_helper=child_helper,
            parent_ref_field=parent_ref_field,
            parent_identifier=parent_identifier,
            node_id=node_id,
            field_name=field_name,
            result=result,
            own_rows=own_rows,
        )


def _store_embedded_rows(
    state: AppState,
    parent_helper: Any,
    node_id: str,
    field_name: str,
    items: list[Any],
    child_helper: Any,
    result: ValidationResult,
) -> None:
    """Store a table's rows as the values a record embeds in ``field_name``.

    For a nested field the record does not own. Stored as records of their own,
    the rows sat in no field of the record and vanished from its table (#676).
    A row that does not validate is reported and kept for correction; the
    field holds the rows that do.

    Args:
        state: Application state.
        parent_helper: The open record's entity helper.
        node_id: ID of the open record.
        field_name: The embedded field.
        items: The table's rows.
        child_helper: Helper of the embedded value type.
        result: ValidationResult to update.
    """
    child_type = parent_helper.nested_fields[field_name]
    valid_fields = set(child_helper.all_fields)
    values: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        cleaned = {k: v for k, v in row_values(item).items() if k in valid_fields}
        if not cleaned:
            continue
        try:
            values.append(child_helper.create(**cleaned).model_dump(exclude_none=True))
        except ValidationError as e:
            result.add_error(child_type, _format_validation_error(child_type, e))
            result.add_failed_item(field_name, item)

    node = state.nodes_by_id[node_id]
    data = node.instance.model_dump() if node.instance else {}
    if holds_exactly_one(parent_helper, field_name):
        data[field_name] = values[0] if values else None
    else:
        data[field_name] = values
    try:
        state.update_node(node_id, parent_helper.create(**data))
    except ValidationError as e:
        parent_type = node.entity_type
        result.add_error(parent_type, _format_validation_error(parent_type, e))
        for item in items:
            if isinstance(item, dict):
                result.add_failed_item(field_name, item)


def _process_child_items(
    state: AppState,
    facade: ProfileFacade,
    items: list[Any],
    child_type: str,
    child_helper: Any,
    parent_ref_field: str | None,
    parent_identifier: str | None,
    node_id: str,
    field_name: str,
    result: ValidationResult,
    *,
    own_rows: bool,
) -> None:
    """Process a list of child items, creating or updating nodes.

    A stored row is given the id of its record (``_node_id``), so the next save
    of the same row updates that record. With ``own_rows``, the row's rows in a
    table of a field its record owns are stored as records under that record,
    not in its data (#844); a single value the row holds stays in its data.

    Args:
        state: Application state.
        facade: Profile facade, for the entity helpers of a row's own rows.
        items: List of item dicts to process.
        child_type: Child entity type.
        child_helper: Child entity's helper.
        parent_ref_field: Field referencing parent.
        parent_identifier: Parent's identifier.
        node_id: Parent node ID.
        field_name: Field name for error tracking.
        result: ValidationResult to update.
        own_rows: Whether to store the row's own rows as records under it.
    """
    for item in items:
        if not isinstance(item, dict):
            continue

        logger.info(f"Processing {child_type} item: {list(item.keys())}")

        item_id = item.get("_node_id") or item.get("alias") or item.get("unique_id")
        existing_node = _find_existing_child_node(state, child_type, item_id, node_id)

        cleaned = _clean_item_for_child_entity(
            item, child_helper, parent_ref_field, parent_identifier
        )
        rows_inside = (
            {
                name: rows
                for name in child_helper.child_fields
                if isinstance(cleaned.get(name), list)
                and (rows := [r for r in cleaned.pop(name) if isinstance(r, dict)])
            }
            if own_rows
            else {}
        )
        if not cleaned:
            continue

        if existing_node:
            stored = _update_existing_child(
                state,
                existing_node,
                child_type,
                child_helper,
                cleaned,
                field_name,
                item,
                result,
            )
        else:
            stored = _create_new_child(
                state,
                child_type,
                child_helper,
                cleaned,
                node_id,
                field_name,
                item,
                result,
            )
        if stored is None:
            continue
        item["_node_id"] = stored
        if rows_inside:
            _store_rows(
                state,
                facade,
                stored,
                child_type,
                cleaned.get("alias") or cleaned.get("unique_id"),
                rows_inside,
                result,
                own_rows=True,
            )


def _update_existing_child(
    state: AppState,
    existing_node: Any,
    child_type: str,
    child_helper: Any,
    cleaned: dict[str, Any],
    field_name: str,
    item: dict[str, Any],
    result: ValidationResult,
) -> str | None:
    """Update an existing child node.

    Args:
        state: Application state.
        existing_node: The existing TreeNode.
        child_type: Child entity type.
        child_helper: Child entity's helper.
        cleaned: Cleaned item data.
        field_name: Field name for error tracking.
        item: Original item dict.
        result: ValidationResult to update.

    Returns:
        The record's id, or None when the row was refused.
    """
    try:
        child_instance = child_helper.create(**cleaned)
        state.update_node(existing_node.id, child_instance)
    except ValidationError as e:
        logger.warning(f"Validation error updating {child_type}: {e}")
        result.add_error(child_type, _format_validation_error(child_type, e))
        result.add_failed_item(field_name, item)
    except Exception as e:  # noqa: BLE001 - a form item's save may fail anywhere; reported as an error on the form
        # Reported like a validation failure: an item that vanishes from the
        # rebuilt form with only a log line is silent data loss in the UI.
        logger.warning(f"Error updating {child_type}: {e}")
        result.add_error(child_type, f"{child_type} could not be saved: {e}")
        result.add_failed_item(field_name, item)
    else:
        return str(existing_node.id)
    return None


def _create_new_child(
    state: AppState,
    child_type: str,
    child_helper: Any,
    cleaned: dict[str, Any],
    node_id: str,
    field_name: str,
    item: dict[str, Any],
    result: ValidationResult,
) -> str | None:
    """Create a new child node.

    Args:
        state: Application state.
        child_type: Child entity type.
        child_helper: Child entity's helper.
        cleaned: Cleaned item data.
        node_id: Parent node ID.
        field_name: Field name for error tracking.
        item: Original item dict.
        result: ValidationResult to update.

    Returns:
        The new record's id, or None when the row was refused.
    """
    try:
        logger.info(f"Creating {child_type} with data: {cleaned}")
        child_instance = child_helper.create(**cleaned)
        created = state.add_node(child_type, child_instance, parent_id=node_id)
    except ValidationError as e:
        logger.warning(f"Validation error creating {child_type} with {cleaned}: {e}")
        result.add_error(child_type, _format_validation_error(child_type, e))
        result.add_failed_item(field_name, item)
    except Exception as e:  # noqa: BLE001 - a form item's save may fail anywhere; reported as an error on the form
        # Reported like a validation failure: an item that vanishes from the
        # rebuilt form with only a log line is silent data loss in the UI.
        logger.warning(f"Error creating {child_type}: {e}")
        result.add_error(child_type, f"{child_type} could not be saved: {e}")
        result.add_failed_item(field_name, item)
    else:
        return str(created.id)
    return None


def rebuild_nested_items_with_failures(
    state: AppState,
    node_id: str,
    helper: Any,
    facade: ProfileFacade,
    failed_items: dict[str, list[dict[str, Any]]],
) -> None:
    """Rebuild nested items after update, including failed items for correction.

    Args:
        state: Application state.
        node_id: ID of the updated node.
        helper: Entity helper.
        facade: Profile facade.
        failed_items: Dict of field_name -> list of failed items to preserve.
    """
    from metaseed.session.nested_items import get_nested_items_for_edit

    updated_node = state.nodes_by_id.get(node_id)
    if updated_node:
        state.current_nested_items = get_nested_items_for_edit(
            updated_node, helper, facade
        )
    else:
        # Fallback - node missing after update; reset to empty.
        state.current_nested_items = {}

    # Add back any items that failed validation so user can fix them
    for field_name, items in failed_items.items():
        if field_name not in state.current_nested_items:
            state.current_nested_items[field_name] = []
        for item in items:
            # Mark as having validation error
            item["_validation_error"] = True
            state.current_nested_items[field_name].append(item)


__all__ = [
    "ValidationResult",
    "materialize_nested_children",
    "rebuild_nested_items_with_failures",
    "store_rows_under",
]


def store_children_and_save(
    manager: DatasetManager,
    facade: ProfileFacade,
    node_id: str,
    form_rows: tuple[dict[str, Any], dict[str, list[Any]]] | None = None,
) -> tuple[ValidationResult, str | None]:
    """Store the open record's table rows as child records and write the dataset.

    The open record's Save and the Save of a row's own form both end here, so a
    row confirmed as saved from either form is on disk. The nested form once
    changed only the session and still answered "Saved"; the record was gone
    when the dataset was next opened (#356).

    Args:
        manager: The manager of the session holding the open record and its
            table rows; the dataset is written through it.
        facade: Profile facade for entity helpers.
        node_id: ID of the open record whose rows are stored.
        form_rows: For a save from a nested form: the open record's row that
            form edits, and the rows of that form's tables, stored under the
            record the row becomes (`store_rows_under`).

    Returns:
        The rows that could not be stored, and the reason the dataset was not
        written (None when it was).
    """
    state = manager.state
    node = state.nodes_by_id[node_id]
    helper = getattr(facade, node.entity_type)
    parent_data = (
        node.instance.model_dump() if hasattr(node.instance, "model_dump") else {}
    )
    result = materialize_nested_children(
        state=state,
        facade=facade,
        node_id=node_id,
        entity_type=node.entity_type,
        parent_identifier=parent_data.get("alias") or parent_data.get("unique_id"),
    )
    if form_rows is not None:
        row, rows_by_field = form_rows
        record = row.get("_node_id")
        if record in state.nodes_by_id:
            # A refused row stays in its form's table, where it was typed.
            result.errors += store_rows_under(
                state, facade, record, rows_by_field
            ).errors
    rebuild_nested_items_with_failures(
        state=state,
        node_id=node_id,
        helper=helper,
        facade=facade,
        failed_items=result.failed_items,
    )
    return result, manager.auto_save()
