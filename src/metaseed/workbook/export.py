"""The Excel workbook of a dataset: built from the client holding it.

What the web interface's Export Excel writes, its Import reads back, and the
command line writes with ``metaseed dataset export -f xlsx`` and
``metaseed example -o out.xlsx`` (#665). It lives in the core, below the web
app, so the command line can write it without loading FastAPI (ADR 004).
"""

from __future__ import annotations

import logging
from io import BytesIO
from typing import TYPE_CHECKING, Any

from openpyxl import Workbook

from metaseed.cell_text import join_list
from metaseed.specs.heading_note import BELONGS_TO, BELONGS_TO_TYPE
from metaseed.workbook.belongs_to import (
    Placement,
    apply_belongs_to_validation,
    holders,
    type_for,
)
from metaseed.workbook.controlled_terms import (
    apply_reference_validations,
    apply_uniqueness_validations,
    apply_validations,
    flag_invalid_cells,
)
from metaseed.workbook.instructions import write_instructions

if TYPE_CHECKING:
    from collections.abc import Mapping

    from metaseed.api import MetaseedClient
from metaseed.workbook.sheet_style import ParentLinks, parent_link_note, style_sheet

# Characters that make Excel/LibreOffice interpret a cell as a formula. A string
# value beginning with one of these (e.g. a collaborator-supplied field like
# ``=HYPERLINK(...)``) would otherwise round-trip into a live formula on export.
FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")

logger = logging.getLogger(__name__)


def _escape_formula(value: object) -> object:
    """Neutralize a formula-injection payload in a string cell value.

    Prefixes a single quote so the value is stored/opened as literal text, not a
    formula (also stops openpyxl from emitting a leading-``=`` string as a
    formula). Non-strings can't be formulas and are returned unchanged.
    """
    if isinstance(value, str) and value.startswith(FORMULA_TRIGGERS):
        return "'" + value
    return value


def _format_cell_value(value: object, is_nested_field: bool) -> str:
    """The text an Excel cell holds for a value.

    Every data cell is text: Excel otherwise reinterprets what it recognises,
    turning gene names into dates and stripping leading zeros from
    identifiers, and a metadata value must survive the round trip byte for
    byte. The guarantee lives here, in the one function the write loop calls,
    rather than in a ``str()`` at the write site (#276).

    Args:
        value: The value to format.
        is_nested_field: Whether this field contains nested entities, in which
            case the cell holds how many.

    Returns:
        The cell's text; empty for None and for an empty value.
    """
    if is_nested_field:
        if isinstance(value, list):
            return str(len(value))
        return "1" if value else "0"
    if isinstance(value, list):
        if value and not isinstance(value[0], dict):
            return join_list(value)
        # An empty scalar list must export as an empty cell: "0" would fail
        # list validation on reimport and silently drop the whole entity.
        return str(len(value)) if value else ""
    if isinstance(value, dict):
        return "[object]"
    if value is None:
        return ""
    return str(value)


#: Where a stored row sits, carried beside its values: the holder's identifier
#: and type, the holder's field that holds it, and the Belongs to type cell.
_PLACEMENT_KEYS = ("_parent", "_parent_type", "_parent_field", "_belongs_to_type")


def _stated_values(data: dict[str, Any]) -> dict[str, str]:
    """The scalar values a row actually states, as strings.

    Nested lists and blanks are left out: a stored row carries every field the
    model declares, most of them empty, while an embedded copy carries only
    what was written.
    """
    return {
        key: str(value)
        for key, value in data.items()
        if key not in _PLACEMENT_KEYS
        and not isinstance(value, list | dict)
        and value not in (None, "")
    }


def _is_contained_in(candidate: dict[str, Any], rows: list[dict[str, Any]]) -> bool:
    """Whether ``candidate`` states nothing that some row does not already say.

    Containment rather than equality, because the stored row is the fuller of
    the two. Identifiers cannot decide this: entities repeat one legitimately —
    every sample carries an attribute tagged ``collection date`` — and matching
    on that deletes real rows.
    """
    stated = _stated_values(candidate)
    return any(
        all(_stated_values(row).get(key) == value for key, value in stated.items())
        for row in rows
    )


def _stored_rows(client: MetaseedClient) -> list[tuple[str, dict[str, Any]]]:
    """Every stored entity as ``(type, data)``, carrying where it sits.

    ``_parent`` is the holding record's identifier, which the copy check and
    the **Belongs to** cell use; ``_parent_type`` and ``_parent_field`` say
    which record and which of its fields hold the row, which the containment
    counts use (#769); ``_belongs_to_type`` is the
    **Belongs to type** cell, because an identifier alone cannot tell an
    investigation's contact from a study's person.
    """
    nodes: dict[str, Any] = {}

    def walk(node: Any) -> None:
        nodes[node.id] = node
        for child in client.get_children(node.id):
            walk(child)

    for root in client.get_roots():
        walk(root)

    rows: list[tuple[str, dict[str, Any]]] = []
    for entity in client.serialize().get("entities", []):
        entity_type = entity.get("_type")
        if not entity_type:
            continue
        data = {k: v for k, v in entity.items() if not k.startswith("_")}
        node = nodes.get(entity.get("_node_id", ""))
        parent_id = client.get_entity(node.id).parent_id if node else None
        parent = client.get_entity(parent_id) if parent_id else None
        if node is not None and parent is not None:
            identifier = _identifier_of(client, parent.entity_type, parent.data)
            data["_parent"] = identifier
            data["_parent_type"] = parent.entity_type
            data["_parent_field"] = node.parent_field
            if identifier and node.parent_field:
                data["_belongs_to_type"] = type_for(
                    client,
                    entity_type,
                    Placement(parent.entity_type, identifier, node.parent_field),
                )
        rows.append((entity_type, data))
    return rows


def _parent_links(
    client: MetaseedClient, entity_type: str, rows: list[dict[str, Any]]
) -> ParentLinks:
    """Where the rows of ``entity_type`` have a parent link (#879).

    The import sets each from **Belongs to**. A field is the parent link of a
    row under one holder type and an ordinary value under another (a MIAPPE
    FactorValue's ``factor_id`` under a Factor and under an ObservationUnit,
    #878), so each row gets the links of the type that holds it. A row written
    without a holder, whose **Belongs to** is empty, has none: its link places
    it.
    """
    if client.find_entity_schema(entity_type) is None:
        return ParentLinks()
    by_holder: dict[str, set[str]] = {}
    for holder in holders(client, entity_type):
        by_holder.setdefault(holder.entity_type, set()).update(
            client.parent_links(entity_type, holder.entity_type)
        )
    notes = {}
    for column in sorted(set().union(*by_holder.values())):
        under = [t for t, links in by_holder.items() if column in links]
        notes[column] = parent_link_note(
            None if len(under) == len(by_holder) else under
        )
    return ParentLinks(
        notes=notes,
        rows=[
            by_holder.get(row["_parent_type"], set())
            if row.get("_belongs_to_type")
            else set()
            for row in rows
        ],
        blank={c for c in notes if all(c in links for links in by_holder.values())},
    )


def _identifier_of(
    client: MetaseedClient, entity_type: str, data: Mapping[str, Any]
) -> str:
    schema = client.find_entity_schema(entity_type)
    field = schema.identifier_field if schema else None
    return str(data.get(field, "")) if field else ""


def collect_rows_by_type(client: MetaseedClient) -> dict[str, list[dict[str, Any]]]:
    # Renamed from collect_entities_by_type: helpers/entity_helpers.py exports
    # a same-named function with a different signature and meaning (dropdown
    # entries), and two public names that differ only by import path invite
    # the wrong one.
    """Group every entity ``client`` holds by its type, each appearing once.

    An entity can be present twice over: as a stored row of its own, and as the
    dict still embedded in its parent's data. Emitting both put every child in
    the sheet twice — with the copy carrying no ``_parent``, since only a
    stored row knows what it hangs from — which read as a column of duplicate
    identifiers and a row belonging to nothing.

    Stored rows are taken first. An embedded dict is emitted only when its
    parent has no stored child of that type -- a child that was never
    materialised -- and no stored row under the same parent already contains
    it. A parent that does have stored children may still carry an old copy of
    them, saved before they were edited; emitting that copy wrote every child
    a second time, as it was before the edits.
    """
    by_type: dict[str, list[dict[str, Any]]] = {}
    emitted: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def emit(entity_type: str, parent: str, data: dict[str, Any]) -> None:
        by_type.setdefault(entity_type, []).append(data)
        emitted.setdefault((entity_type, parent), []).append(data)

    def walk_embedded(entity_type: str, data: dict[str, Any]) -> None:
        schema = client.find_entity_schema(entity_type)
        if schema is None:
            return
        parent = _identifier_of(client, entity_type, data)
        for field_name, nested_type in schema.nested_fields.items():
            if (nested_type, parent) in stored_children:
                continue
            for item in data.get(field_name) or []:
                if not isinstance(item, dict):
                    continue
                if not _is_contained_in(item, emitted.get((nested_type, parent), [])):
                    emit(nested_type, parent, item)
                walk_embedded(nested_type, item)

    rows = _stored_rows(client)
    stored_children = {
        (entity_type, str(data["_parent"]))
        for entity_type, data in rows
        if data.get("_parent")
    }
    for entity_type, data in rows:
        emit(entity_type, str(data.get("_parent", "")), data)
    for entity_type, data in rows:
        walk_embedded(entity_type, data)

    return by_type


def build_workbook_from_client(client: MetaseedClient) -> Workbook:
    """Build the workbook for a dataset, from the client holding it.

    Takes the client rather than an application's own state object, because
    that is the one thing every caller has: the hub kept a copy of this
    function for exactly that reason, and the copy did not gain the dropdowns,
    the tables or the descriptions this one has.
    """
    entities_by_type = collect_rows_by_type(client)

    # Children live on their own sheet, linked by ``_parent``; a parent's own
    # copy of its nested list is emptied by the flat serialization. So count the
    # children each record holds in each field, keyed by (holder type, holder
    # identifier, field) -- reading the emptied list reported 0 for every
    # parent, and a key without the field gave every field of one child type
    # the total of all of them (#769).
    child_counts: dict[tuple[str, str, str], int] = {}
    for child_rows in entities_by_type.values():
        for child_row in child_rows:
            holder = child_row.get("_parent")
            if holder and child_row.get("_parent_field"):
                key = (
                    str(child_row.get("_parent_type")),
                    str(holder),
                    str(child_row["_parent_field"]),
                )
                child_counts[key] = child_counts.get(key, 0) + 1

    spec = _load_spec(client)

    wb = Workbook()
    wb.remove(wb.active)
    write_instructions(wb)

    # Kept so the controlled columns can be restricted once every sheet exists.
    sheets: dict[str, Any] = {}
    columns_by_entity: dict[str, list[str]] = {}
    fields_by_entity: dict[str, dict[str, Any]] = {}

    for entity_type in client.list_entity_types():
        schema = client.get_entity_schema(entity_type)

        ws = wb.create_sheet(entity_type)
        sheets[entity_type] = ws
        nested_types = schema.nested_fields  # field name -> contained entity type
        columns = list(schema.all_field_names)
        if holders(client, entity_type):
            columns += [BELONGS_TO_TYPE, BELONGS_TO]
        columns_by_entity[entity_type] = columns
        fields_by_entity[entity_type] = _field_specs(spec, entity_type)

        ws.append(columns)

        entities = entities_by_type.get(entity_type, [])
        for row_offset, entity_data in enumerate(entities, start=2):
            parent_id = _identifier_of(client, entity_type, entity_data)
            for col_offset, col in enumerate(columns, start=1):
                if col == BELONGS_TO_TYPE:
                    text = _format_cell_value(
                        entity_data.get("_belongs_to_type", ""), False
                    )
                elif col == BELONGS_TO:
                    # Written with its type or not at all: a row whose
                    # holding field is unknown has an identifier the import
                    # could not place.
                    text = (
                        _format_cell_value(entity_data.get("_parent", ""), False)
                        if entity_data.get("_belongs_to_type")
                        else ""
                    )
                elif col in nested_types:
                    # How many children this field holds for this row.
                    text = _format_cell_value(
                        child_counts.get((entity_type, parent_id, col), 0), False
                    )
                else:
                    text = _format_cell_value(entity_data.get(col, ""), False)
                cell = ws.cell(
                    row=row_offset, column=col_offset, value=_escape_formula(text)
                )
                # Stored as text as well as written as text: the number format
                # keeps Excel from reinterpreting the cell when it is edited.
                cell.number_format = "@"

        style_sheet(
            ws,
            columns,
            fields_by_entity[entity_type],
            len(entities),
            _rules_for(spec, entity_type),
            _parent_links(client, entity_type, entities),
        )

    # A column the specification controls becomes a dropdown, and the terms are
    # written into a hidden sheet with what they came from. See
    # metaseed.workbook.controlled_terms.
    term_ranges: dict[tuple[str, str], str] = {}
    apply_validations(wb, sheets, columns_by_entity, fields_by_entity, term_ranges)
    apply_reference_validations(client, sheets, columns_by_entity)
    apply_belongs_to_validation(wb, client, sheets, columns_by_entity)
    apply_uniqueness_validations(client, sheets, columns_by_entity, fields_by_entity)
    # Validation stops at the keyboard; pasted values need a check that keeps
    # looking.
    flag_invalid_cells(client, sheets, columns_by_entity, fields_by_entity, term_ranges)

    return wb


def _load_spec(client: MetaseedClient) -> Any:
    """The dataset's :class:`ProfileSpec`, or ``None`` when it cannot be loaded.

    A workbook must still export when the specification cannot be loaded, just
    without the dropdowns, notes and rules that come from it.
    """
    from metaseed.specs.loader import SpecLoadError

    try:
        return client.profile_spec
    except SpecLoadError as exc:
        logger.warning(
            "exporting %s %s without its specification: %s",
            client.profile,
            client.version,
            exc,
        )
        return None


def _field_specs(spec: Any, entity_type: str) -> dict[str, Any]:
    """Field name -> its :class:`FieldSpec` for one entity, or empty if unknown."""
    entity = spec.entities.get(entity_type) if spec is not None else None
    fields = getattr(entity, "fields", None)
    return {field.name: field for field in fields} if fields else {}


def _rules_for(spec: Any, entity_type: str) -> list[Any]:
    """The profile's validation rules that apply to one entity."""
    from metaseed.specs.schema import applies_to_entity

    if spec is None:
        return []
    return [
        rule
        for rule in spec.validation_rules
        if applies_to_entity(rule.applies_to, entity_type)
    ]


def workbook_bytes(client: MetaseedClient) -> bytes:
    """The ``.xlsx`` file of the workbook for the dataset ``client`` holds.

    What the interface's Export Excel writes and its Import reads back; the
    command line writes the same file (#665).
    """
    output = BytesIO()
    build_workbook_from_client(client).save(output)
    return output.getvalue()
