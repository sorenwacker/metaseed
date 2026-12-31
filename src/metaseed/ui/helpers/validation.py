"""Validation helpers for entity update operations.

Contains the ValidationResult dataclass and helper functions for processing
reference-linked children during entity updates.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from metaseed.api import ValidationError
from metaseed.forms import row_values
from metaseed.web.tables import parent_reference_values

if TYPE_CHECKING:
    from metaseed.api import EntitySchema, MetaseedClient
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

    def add_refusal(self, description: str) -> None:
        """Record a row that was refused, with why.

        Args:
            description: The row and its problems, from `describe_refusal`.
        """
        self.errors.append(description)

    def has_errors(self) -> bool:
        """Check if any validation errors occurred.

        Returns:
            True if there are validation errors, False otherwise.
        """
        return len(self.errors) > 0


def describe_refusal(
    client: MetaseedClient,
    entity_type: str,
    data: Mapping[str, Any],
    error: ValidationError,
) -> str:
    """A refused row and why, as a person reads it.

    *Sample S1: Depth cm: Input should be greater than or equal to 0*. The
    save said *Sample: Input should be greater than or equal to 0*, which
    names neither the row nor the field.

    Args:
        client: The client holding the dataset.
        entity_type: The row's entity type.
        data: The row's values.
        error: The refusal its values met.
    """
    schema = client.find_entity_schema(entity_type)
    problems = []
    for entry in error.errors:
        name = str(entry.get("field") or "").split(".")[0]
        shown = schema.field_label(name) if schema is not None and name else name
        message = str(entry.get("message") or "")
        problems.append(f"{shown}: {message}" if shown else message)
    record = client.label_of(entity_type, data)
    return f"{entity_type} {record}: {'; '.join(problems) or error}"


def _format_validation_error(error: ValidationError) -> str:
    """Format the client's ValidationError into a human-readable message.

    Args:
        error: The refusal, one entry per field (``field``, ``message``,
            ``rule``).

    Returns:
        Human-readable error message.
    """
    err: Mapping[str, Any] = error.errors[0] if error.errors else {}

    def fields_breaking(rule: str) -> str:
        return ", ".join(
            str(e.get("field") or "").split(".")[0]
            for e in error.errors
            if e.get("rule") == rule
        )

    if err.get("rule") == "missing":
        return f"Missing required: {fields_breaking('missing')}"
    if err.get("rule") == "extra_forbidden":
        return f"Unknown fields: {fields_breaking('extra_forbidden')}"
    return str(err.get("message") or error)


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
        node_data = node.data
        if node_data.get("alias") == item_id or node_data.get("unique_id") == item_id:
            return node

    return None


def _clean_item_for_child_entity(
    item: dict[str, Any],
    child_schema: EntitySchema,
    parent_links: dict[str, str],
) -> dict[str, Any]:
    """Clean and prepare an item dict for creating/updating a child entity.

    Args:
        item: The raw item dict from the form.
        child_schema: The child entity type's schema.
        parent_links: The row's parent links with the parent's values
            (:func:`metaseed.web.tables.parent_reference_values`), set before
            the row is validated, as the engine sets them when it stores it.

    Returns:
        Cleaned dict with only valid fields and the parent links set.
    """
    valid_fields = set(child_schema.all_field_names)
    cleaned = {k: v for k, v in row_values(item).items() if k in valid_fields}
    cleaned.update(parent_links)
    return cleaned


def materialize_nested_children(
    state: AppState,
    node_id: str,
    entity_type: str,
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
        state: Application state containing nodes, nested items and the
            client.
        node_id: ID of the parent node being updated.
        entity_type: Parent entity type (e.g., "Run").

    Returns:
        ValidationResult with any errors and failed items.
    """
    result = ValidationResult()
    _store_rows(
        state,
        node_id,
        entity_type,
        state.current_nested_items,
        result,
        own_rows=False,
    )
    return result


def store_rows_under(
    state: AppState,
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
        node_id: The record the rows belong under.
        rows_by_field: The rows by field name.

    Returns:
        The rows that could not be stored and why.
    """
    node = state.nodes_by_id[node_id]
    result = ValidationResult()
    _store_rows(
        state,
        node_id,
        node.entity_type,
        rows_by_field,
        result,
        own_rows=True,
    )
    return result


def _store_rows(
    state: AppState,
    node_id: str,
    entity_type: str,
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

    client = state.get_or_create_client()
    parent_schema = client.find_entity_schema(entity_type)
    if parent_schema is None:
        return
    embedded = set(parent_schema.nested_fields) - set(parent_schema.child_fields)

    for field_name, items in rows_by_field.items():
        child_type = infer_entity_type_from_field(client, entity_type, field_name)
        if not child_type:
            continue

        child_schema = client.find_entity_schema(child_type)
        if child_schema is None:
            continue

        if field_name in embedded:
            _store_embedded_rows(
                state, client, parent_schema, node_id, field_name, items, result
            )
            continue

        holder = state.nodes_by_id.get(node_id)
        holder_data = dict(holder.data) if holder is not None else {}

        _process_child_items(
            state=state,
            items=items,
            child_schema=child_schema,
            parent_links=parent_reference_values(
                client, entity_type, holder_data, child_type
            ),
            node_id=node_id,
            field_name=field_name,
            result=result,
            own_rows=own_rows,
            # The field a new row goes into, when the record holds its children
            # there; a reference-linked child sits in no field (ADR 006).
            holds_rows=field_name in parent_schema.child_fields,
        )


def _store_embedded_rows(
    state: AppState,
    client: MetaseedClient,
    parent_schema: EntitySchema,
    node_id: str,
    field_name: str,
    items: list[Any],
    result: ValidationResult,
) -> None:
    """Store a table's rows as the values a record embeds in ``field_name``.

    For a nested field the record does not own. Stored as records of their own,
    the rows sat in no field of the record and vanished from its table (#676).
    A row that does not validate is reported and kept for correction; the
    field holds the rows that do.

    Args:
        state: Application state.
        client: The client holding the open dataset.
        parent_schema: The open record's entity schema.
        node_id: ID of the open record.
        field_name: The embedded field.
        items: The table's rows.
        result: ValidationResult to update.
    """
    child_type = parent_schema.nested_fields[field_name]
    valid_fields = set(client.get_entity_schema(child_type).all_field_names)
    values: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        cleaned = {k: v for k, v in row_values(item).items() if k in valid_fields}
        if not cleaned:
            continue
        try:
            values.append(client.check_data(child_type, cleaned))
        except ValidationError as e:
            result.add_refusal(describe_refusal(client, child_type, cleaned, e))
            result.add_failed_item(field_name, item)

    node = state.nodes_by_id[node_id]
    data = dict(node.data)
    if client.holds_exactly_one(parent_schema.name, field_name):
        data[field_name] = values[0] if values else None
    else:
        data[field_name] = values
    try:
        state.update_node(node_id, data)
    except ValidationError as e:
        result.add_error(node.entity_type, _format_validation_error(e))
        for item in items:
            if isinstance(item, dict):
                result.add_failed_item(field_name, item)


def _process_child_items(
    state: AppState,
    items: list[Any],
    child_schema: EntitySchema,
    parent_links: dict[str, str],
    node_id: str,
    field_name: str,
    result: ValidationResult,
    *,
    own_rows: bool,
    holds_rows: bool,
) -> None:
    """Process a list of child items, creating or updating nodes.

    A stored row is given the id of its record (``_node_id``), so the next save
    of the same row updates that record. With ``own_rows``, the row's rows in a
    table of a field its record owns are stored as records under that record,
    not in its data (#844); a single value the row holds stays in its data.

    Args:
        state: Application state.
        items: List of item dicts to process.
        child_schema: The child entity type's schema.
        parent_links: The rows' parent links with the parent's values.
        node_id: Parent node ID.
        field_name: The table's field.
        result: ValidationResult to update.
        own_rows: Whether to store the row's own rows as records under it.
        holds_rows: Whether the parent holds its children in ``field_name``,
            which a new row's record then records as its parent field.
    """
    child_type = child_schema.name
    for item in items:
        if not isinstance(item, dict):
            continue

        logger.info(f"Processing {child_type} item: {list(item.keys())}")

        item_id = item.get("_node_id") or item.get("alias") or item.get("unique_id")
        existing_node = _find_existing_child_node(state, child_type, item_id, node_id)

        cleaned = _clean_item_for_child_entity(item, child_schema, parent_links)
        rows_inside = (
            {
                name: rows
                for name in child_schema.child_fields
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
                cleaned,
                field_name,
                item,
                result,
            )
        else:
            stored = _create_new_child(
                state,
                child_type,
                cleaned,
                node_id,
                field_name,
                item,
                result,
                parent_field=field_name if holds_rows else None,
            )
        if stored is None:
            continue
        item["_node_id"] = stored
        if rows_inside:
            _store_rows(
                state,
                stored,
                child_type,
                rows_inside,
                result,
                own_rows=True,
            )


def _update_existing_child(
    state: AppState,
    existing_node: Any,
    child_type: str,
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
        cleaned: Cleaned item data.
        field_name: Field name for error tracking.
        item: Original item dict.
        result: ValidationResult to update.

    Returns:
        The record's id, or None when the row was refused.
    """
    try:
        state.update_node(existing_node.id, cleaned)
    except ValidationError as e:
        logger.warning(f"Validation error updating {child_type}: {e}")
        result.add_refusal(
            describe_refusal(state.get_or_create_client(), child_type, cleaned, e)
        )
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
    cleaned: dict[str, Any],
    node_id: str,
    field_name: str,
    item: dict[str, Any],
    result: ValidationResult,
    *,
    parent_field: str | None,
) -> str | None:
    """Create a new child node in ``parent_field`` of its parent.

    Without the field, a parent holding the type in several fields (a SEEK
    Study's three Person fields) refused the row as ambiguous, and a Person
    added to *Experimentalists* was never stored.

    Args:
        state: Application state.
        child_type: Child entity type.
        cleaned: Cleaned item data.
        node_id: Parent node ID.
        field_name: The table's field, for error tracking.
        item: Original item dict.
        result: ValidationResult to update.
        parent_field: The parent field the record goes into, or None for a
            reference-linked child.

    Returns:
        The new record's id, or None when the row was refused.
    """
    try:
        logger.info(f"Creating {child_type} with data: {cleaned}")
        created = state.add_node(
            child_type, cleaned, parent_id=node_id, parent_field=parent_field
        )
    except ValidationError as e:
        logger.warning(f"Validation error creating {child_type} with {cleaned}: {e}")
        result.add_refusal(
            describe_refusal(state.get_or_create_client(), child_type, cleaned, e)
        )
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
    failed_items: dict[str, list[dict[str, Any]]],
) -> None:
    """Rebuild nested items after update, including failed items for correction.

    Args:
        state: Application state.
        node_id: ID of the updated node.
        failed_items: Dict of field_name -> list of failed items to preserve.
    """
    from metaseed.session.nested_items import get_nested_items_for_edit

    updated_node = state.nodes_by_id.get(node_id)
    if updated_node:
        state.current_nested_items = get_nested_items_for_edit(
            updated_node, state.get_or_create_client()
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
    result = materialize_nested_children(
        state=state,
        node_id=node_id,
        entity_type=node.entity_type,
    )
    if form_rows is not None:
        row, rows_by_field = form_rows
        record = row.get("_node_id")
        if record in state.nodes_by_id:
            # A refused row stays in its form's table, where it was typed.
            result.errors += store_rows_under(state, record, rows_by_field).errors
    rebuild_nested_items_with_failures(
        state=state,
        node_id=node_id,
        failed_items=result.failed_items,
    )
    return result, manager.auto_save()
