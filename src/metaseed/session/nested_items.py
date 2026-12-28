"""The nested rows of a record, as the forms and pickers show them.

Contains utility functions for walking nested entities, extracting
nested items, and collecting entities by type.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

    from metaseed.api import EntitySchema, MetaseedClient
    from metaseed.session.state import AppState, NestedEditContext


def to_dict(item: Any, exclude_none: bool = True) -> dict[str, Any] | None:
    """Convert an item to a plain dictionary.

    Handles Pydantic models, mappings, and other types consistently.

    Args:
        item: Item to convert (Pydantic model, mapping, or other).
        exclude_none: Whether to exclude None values from model_dump.

    Returns:
        Dictionary representation, or None if item cannot be converted.
    """
    if hasattr(item, "model_dump"):
        dumped: dict[str, Any] = item.model_dump(exclude_none=exclude_none)
        return dumped
    if isinstance(item, Mapping):
        return dict(item)
    return None


def walk_nested_entities(
    data: dict[str, Any],
    entity_type: str,
    client: MetaseedClient,
) -> list[tuple[str, dict[str, Any]]]:
    """Walk nested entities recursively, yielding (type, data) tuples.

    Traverses nested entity fields and collects all nested items
    with their types. Useful for collecting entities by type.

    Args:
        data: Root entity data dictionary.
        entity_type: Type of the root entity.
        client: The client whose schemas say which fields nest entities.

    Returns:
        List of (entity_type, data_dict) tuples for all nested entities.
    """
    results: list[tuple[str, dict[str, Any]]] = []

    def _walk(current_data: dict[str, Any], current_type: str) -> None:
        schema = client.find_entity_schema(current_type)
        if schema is None:
            return

        for field_name, nested_type in schema.nested_fields.items():
            nested_items = current_data.get(field_name)
            if not nested_items or not isinstance(nested_items, list):
                continue

            for item in nested_items:
                item_data = to_dict(item)
                if item_data:
                    results.append((nested_type, item_data))
                    _walk(item_data, nested_type)

    _walk(data, entity_type)
    return results


def extract_nested_items(
    record: Any, schema: EntitySchema
) -> dict[str, list[dict[str, Any]]]:
    """The items a record holds in its nested fields, as dictionaries.

    Args:
        record: The record's values, as a mapping or a model instance.
        schema: The record's entity schema, for its nested fields.

    Returns:
        Dictionary mapping nested field names to lists of item dicts.
    """
    result: dict[str, list[dict[str, Any]]] = {}
    data = to_dict(record) or {}
    for field_name in schema.nested_fields:
        if data.get(field_name):
            items = data[field_name]
            if isinstance(items, list):
                result[field_name] = [
                    item.model_dump() if hasattr(item, "model_dump") else item
                    for item in items
                ]

    return result


def extract_nested_from_tree(
    node: Any, client: MetaseedClient | None = None
) -> dict[str, list[dict[str, Any]]]:
    """Extract nested items from tree children.

    When entities are created via MCP with parent_id, child entities are
    stored as separate tree nodes, not as nested objects in the parent.
    This function reconstructs the nested items from the tree structure.

    Children are matched by:
    1. The parent field the child records (e.g., Study.samples -> Sample)
    2. Reference fields pointing to this entity (e.g., File.run_ref -> Run)

    Args:
        node: TreeNode with potential children.
        client: Optional client, to find children via reference fields.

    Returns:
        Dictionary mapping field names to lists of child entity dicts.
    """
    result: dict[str, list[dict[str, Any]]] = {}

    if not node.children:
        return result

    # A child held in a parent field carries that field (ADR 006). Only a child
    # linked through its own reference field needs a grouping key here.
    type_to_field: dict[str, str] = {}

    # Also find children via reference fields (e.g., File.run_ref -> Run)
    # These use a synthetic field name based on entity type (e.g., "files" for File)
    if client is not None:
        parent_type = node.entity_type

        for child in node.children:
            if getattr(child, "parent_field", None):
                continue  # Held in a recorded parent field

            # Check if child has a reference field pointing to this parent,
            # through the schema's reference fields, not by hand-parsing the
            # spec.
            child_schema = client.find_entity_schema(child.entity_type)
            if child_schema:
                for target_type, _target in child_schema.reference_fields.values():
                    if target_type == parent_type:
                        # Synthetic grouping key; internal to this dict, but
                        # naive pluralization ("Study" -> "studys") reads as
                        # a guessed field name, which this module family
                        # promises never to do.
                        key = f"_referenced_{child.entity_type.lower()}"
                        type_to_field[child.entity_type] = key
                        break

    for child in node.children:
        field_name = getattr(child, "parent_field", None) or type_to_field.get(
            child.entity_type
        )
        if not field_name:
            continue

        if field_name not in result:
            result[field_name] = []

        if child.data:
            child_data = dict(child.data)
            # Add node_id for reference when editing
            child_data["_node_id"] = child.id
            result[field_name].append(child_data)

    return result


def get_nested_items_for_edit(
    node: Any, client: MetaseedClient
) -> dict[str, list[dict[str, Any]]]:
    """Get all nested items for editing: stored children, else the embedded copy.

    This is the canonical function for getting nested items when editing an entity.
    For each field it takes:
    1. The tree's child nodes, including children linked via reference fields
       (e.g., File.run_ref -> Run), when the field has any;
    2. otherwise the instance's own nested items (an inline nested object, or a
       copy saved before the children were stored as records).

    Args:
        node: TreeNode being edited.
        client: The client holding it, for its type's nested fields and its
            children's reference fields.

    Returns:
        Dictionary mapping field names to lists of entity dicts.
    """
    result: dict[str, list[dict[str, Any]]] = {}

    # First, get items from the record's own values
    schema = client.find_entity_schema(node.entity_type)
    if node.data and schema is not None:
        instance_items = extract_nested_items(node.data, schema)
        for field_name, items in instance_items.items():
            # Only include actual dicts, not string references
            result[field_name] = [item for item in items if isinstance(item, dict)]

    # The stored child records replace an embedded copy of the same field: the
    # copy may predate edits to the records (a renamed Source kept its old name
    # in the Study's table). A copy is shown only for a field with no stored
    # record, as the Excel export does.
    tree_items = extract_nested_from_tree(node, client)
    for field_name, items in tree_items.items():
        if items:
            result[field_name] = list(items)

    return result


def _rows_by_node_id(rows: list[Any]) -> dict[str, dict[str, Any]]:
    return {
        row["_node_id"]: row
        for row in rows
        if isinstance(row, dict) and row.get("_node_id")
    }


def reconcile_nested_rows(
    kept: dict[str, list[Any]],
    before: dict[str, list[dict[str, Any]]],
    after: dict[str, list[dict[str, Any]]],
) -> dict[str, list[Any]]:
    """Reconcile an open form's nested rows with its record's reloaded children.

    The rows of the open record's tables hold work not yet saved (a cell typed,
    a row added or removed), so a reload cannot simply rebuild them from the
    file; nor can it restore them as they were, since the reload exists to pick
    up what an agent wrote to the file, and stale rows made the next save undo
    that. Each row is compared with the child it stands for, before and after
    the reload:

    - a row with no stored record (added in the browser) is kept;
    - a row whose record left the file is dropped;
    - a row whose record changed in the file takes the file's values;
    - any other row is kept, with its unsaved edits;
    - a record new to the file gains a row at the end; a record that was
      already there but has no row (removed in the browser) stays removed.

    Args:
        kept: The rows as the form holds them, by field.
        before: The record's children as they were loaded before the reload.
        after: The record's children as reloaded.

    Returns:
        The reconciled rows by field. A row that is kept is the same object, so
        a caller can tell a surviving row from a replaced one by identity.
    """
    result: dict[str, list[Any]] = {}
    for field_name in dict.fromkeys([*kept, *after]):
        kept_rows = kept.get(field_name, [])
        was = _rows_by_node_id(before.get(field_name, []))
        now = _rows_by_node_id(after.get(field_name, []))
        rows: list[Any] = []
        for row in kept_rows:
            node_id = row.get("_node_id") if isinstance(row, dict) else None
            if node_id is None:
                rows.append(row)
            elif node_id not in now:
                continue
            elif now[node_id] != was.get(node_id):
                rows.append(now[node_id])
            else:
                rows.append(row)
        seen = set(_rows_by_node_id(kept_rows))
        rows.extend(
            row
            for node_id, row in now.items()
            if node_id not in was and node_id not in seen
        )
        if rows or field_name in kept:
            result[field_name] = rows
    return result


def nested_chain_surviving(
    stack: list[NestedEditContext],
    kept: dict[str, list[Any]],
    reconciled: dict[str, list[Any]],
) -> list[NestedEditContext]:
    """The nested-edit chain that survives a reconciliation of the form's rows.

    The chain's first context names a row of the open record by index. If that
    row survived unchanged (the same object is still among the reconciled
    rows), the index is updated to where it now sits and the whole chain
    survives: the deeper contexts live in the first one's own rows, which the
    reload did not touch. Otherwise the chain is cut.

    Args:
        stack: The nested-edit chain before the reload.
        kept: The rows the chain's indices referred to.
        reconciled: The rows after reconciliation.

    Returns:
        The chain, with its first index updated, or an empty list.
    """
    if not stack:
        return stack
    context = stack[0]
    old_rows = kept.get(context.field_name, [])
    if context.row_idx >= len(old_rows):
        return []
    row = old_rows[context.row_idx]
    new_rows = reconciled.get(context.field_name, [])
    new_idx = next((i for i, r in enumerate(new_rows) if r is row), None)
    if new_idx is None:
        return []
    context.row_idx = new_idx
    return stack


class _Options:
    """The picker's options by entity type, each identifier offered once.

    Every entity is present twice over: as a stored node, and as the dict
    still embedded in its parent's data. Offered both ways, the dropdown
    listed each row twice. Two options with one value are indistinguishable
    to whoever is choosing — picking either writes the same identifier — so
    the second is dropped. (The export could not do this: two rows sharing an
    identifier can still be two records. See f9efabc.)
    """

    def __init__(self, client: MetaseedClient) -> None:
        self.client = client
        self.by_type: dict[str, list[dict[str, Any]]] = {}
        self.seen: set[tuple[str, str]] = set()

    def identity(self, entity_type: str, data: dict[str, Any]) -> tuple[str, str]:
        """The identifier a reference names this entity by, and its label.

        Both from the type's schema (#756): the identifier field is what every
        reference targets, and a list of usual names missed every profile
        keyed otherwise (``occurrenceID``, ``filename``).
        """
        schema = self.client.find_entity_schema(entity_type)
        if schema is None or not data:
            return "", ""
        identifier = self.client.identifier_of(entity_type, data) or ""
        # The picker shows the identifier and, beside it, a label that says
        # more: the record's label where it is another value (a declared
        # ``is_label``), else the first text in the profile's field order that
        # is neither the identifier nor a reference (MIAPPE's ``title``).
        label = self.client.label_of(entity_type, data)
        if label in ("", identifier):
            skip = {schema.identifier_field, *schema.reference_fields}
            label = next(
                (
                    data[name]
                    for name in schema.all_field_names
                    if name not in skip
                    and isinstance(data.get(name), str)
                    and data[name]
                ),
                identifier,
            )
        return identifier, label

    def add(self, entity_type: str, data: dict[str, Any]) -> None:
        """Offer one entity, unless its identifier is already offered."""
        identifier, label = self.identity(entity_type, data)
        if identifier:
            if (entity_type, identifier) in self.seen:
                return
            self.seen.add((entity_type, identifier))
        self.by_type.setdefault(entity_type, []).append(
            {"value": identifier, "label": label, "data": data}
        )

    def add_with_nested(self, entity_type: str, data: dict[str, Any]) -> None:
        """Offer an entity and every entity nested in its data."""
        self.add(entity_type, data)
        for nested_type, nested_data in walk_nested_entities(
            data, entity_type, self.client
        ):
            self.add(nested_type, nested_data)


def _items_being_edited(
    state: AppState, client: MetaseedClient
) -> Iterator[tuple[str, dict[str, Any]]]:
    """The nested rows of the form open now, as (entity type, data)."""
    if not state.editing_node_id:
        return
    editing_node = state.nodes_by_id.get(state.editing_node_id)
    if editing_node is None:
        return
    schema = client.find_entity_schema(editing_node.entity_type)
    if schema is None:
        return
    for field_name, items in state.current_nested_items.items():
        nested_type = schema.nested_fields.get(field_name)
        if nested_type is None:
            continue
        for item in items:
            item_data = item if isinstance(item, dict) else to_dict(item)
            if item_data:
                yield nested_type, item_data


def collect_entities_by_type(state: AppState) -> dict[str, list[dict[str, Any]]]:
    """Collect all entities (root and nested) organized by type.

    Traverses nodes_by_id and nested items to extract all entities.

    Args:
        state: Application state containing nodes, nested items and the
            client.

    Returns:
        Dictionary mapping entity type to list of entity data:
        {
            "ObservationUnit": [
                {"value": "OU-1", "label": "Obs Unit 1", "data": {...}},
                ...
            ],
            ...
        }
    """
    client = state.get_or_create_client()
    options = _Options(client)
    for node in state.nodes_by_id.values():
        options.add_with_nested(node.entity_type, dict(node.data))
    # The rows of the form being edited, not yet saved into their parent.
    for nested_type, item_data in _items_being_edited(state, client):
        options.add_with_nested(nested_type, item_data)
    return options.by_type


__all__ = [
    "collect_entities_by_type",
    "extract_nested_from_tree",
    "extract_nested_items",
    "get_nested_items_for_edit",
    "to_dict",
    "walk_nested_entities",
]
