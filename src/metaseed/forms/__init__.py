"""Profile-driven form generation.

Turns a profile's entity schema into render-agnostic form metadata: the fields,
which are required, their types, options, and ontology hints, plus helpers to
collect and validate submitted values. It depends only on the client's
:class:`~metaseed.api.EntitySchema` of a type, not on any web framework, so downstream apps can build forms in any renderer
(HTML, a SPA, a CLI prompt) without importing the metaseed web app.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from metaseed.cell_text import holds_plain_list, split_list
from metaseed.specs.schema import PRIMITIVE_TYPES

if TYPE_CHECKING:
    from metaseed.api import EntitySchema, MetaseedClient, ValidationError

__all__ = [
    "FormContext",
    "cell_value",
    "collect_form_values",
    "field_errors_from_validation",
    "filter_fields",
    "form_field_groups",
    "form_value",
    "format_validation_errors",
    "get_field_data",
    "is_nested_field",
    "mark_auto_fields",
]


@dataclass
class FormContext:
    """Context for rendering entity forms.

    Encapsulates the common data needed to render entity forms,
    reducing parameter counts in rendering functions.
    """

    entity_type: str
    schema: EntitySchema | None
    values: dict[str, Any]
    node_id: str | None = None
    auto_fields: set[str] = field(default_factory=set)
    inline_tables: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def is_edit(self) -> bool:
        """Whether this is an edit form (vs create)."""
        return self.node_id is not None

    @property
    def description(self) -> str:
        """Entity description from the schema."""
        return self.schema.description if self.schema else ""

    @property
    def ontology_term(self) -> str:
        """Ontology term from the schema."""
        return (self.schema.ontology_term or "") if self.schema else ""

    def get_fields(self) -> list[dict[str, Any]]:
        """Get all field data for this entity."""
        return get_field_data(self.schema) if self.schema else []

    def get_required_fields(self) -> list[dict[str, Any]]:
        """Get required fields that do not hold entities."""
        return form_field_groups(self.get_fields())["required_fields"]

    def get_optional_fields(self) -> list[dict[str, Any]]:
        """Get optional fields that do not hold entities."""
        return form_field_groups(self.get_fields())["optional_fields"]

    def get_nested_fields(self) -> list[dict[str, Any]]:
        """Get fields that hold entities, required or not."""
        return form_field_groups(self.get_fields())["nested_fields"]


def filter_fields(
    fields: list[dict[str, Any]],
    *,
    required: bool | None = None,
    exclude_nested: bool = False,
    nested_only: bool = False,
) -> list[dict[str, Any]]:
    """Filter field list by criteria.

    Args:
        fields: List of field dicts from get_field_data().
        required: If True, only required fields. If False, only optional.
        exclude_nested: If True, exclude nested entity fields.
        nested_only: If True, only include nested entity fields.

    Returns:
        Filtered list of fields.
    """
    result = fields
    if required is not None:
        result = [f for f in result if f["required"] == required]
    if exclude_nested:
        result = [f for f in result if not is_nested_field(f)]
    if nested_only:
        result = [f for f in result if is_nested_field(f)]
    return result


def form_field_groups(
    fields: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Split fields into the form's sections, each field in exactly one.

    A field holding entities -- a list of entities or a single entity -- is
    listed only among ``nested_fields`` and rendered as its table, required or
    not (ADR 006). Required entity fields used to be listed among the required
    fields as well, so a required ``publisher`` appeared twice.

    Args:
        fields: Field dicts from :func:`get_field_data`.

    Returns:
        ``required_fields``, ``optional_fields`` and ``nested_fields``, keyed
        as the form templates expect them.
    """
    return {
        "required_fields": filter_fields(fields, required=True, exclude_nested=True),
        "optional_fields": filter_fields(fields, required=False, exclude_nested=True),
        "nested_fields": filter_fields(fields, nested_only=True),
    }


def get_field_data(
    schema: EntitySchema, exclude_nesting_of: str | None = None
) -> list[dict[str, Any]]:
    """Get field data for template rendering.

    Args:
        schema: The entity type's schema.
        exclude_nesting_of: Leave out the fields nesting this entity type: a
            new SEEK Sample made under a Sample does not offer its own
            ``derived_from``.

    Returns:
        List of field dicts for template rendering.
    """
    fields = []
    for info in schema.fields:
        if exclude_nesting_of and info.items == exclude_nesting_of:
            continue

        field_data = {
            "name": info.name,
            "display_label": info.display_label,
            "type": info.type,
            "required": info.required,
            "description": info.description,
            "items": info.items,
            "ontologies": info.ontologies,
        }
        # Richer per-field metadata (#98): present only when the field declares
        # it. ``allowed_values`` is the enum the form offers as a dropdown;
        # ``options`` are suggestions it lists beside a text box (#776).
        for key in ("allowed_values", "example", "options", "unit", "label", "tier"):
            value = getattr(info, key)
            if value is not None:
                field_data[key] = value
        # Renderers branch on this instead of keeping their own list of value
        # types: a template's copy omitted `uri`, so a list of IRIs rendered as
        # a nested entity list.
        field_data["nested"] = is_nested_field(field_data)
        fields.append(field_data)
    return fields


def mark_auto_fields(
    client: MetaseedClient,
    schema: EntitySchema,
    values: dict[str, Any],
    parent_type: str | None = None,
    parent_data: dict[str, Any] | None = None,
) -> set[str]:
    """Put the values metaseed sets into ``values`` and name their fields.

    A form shows these read-only, marked *(auto)*: ``miappe_version``, the
    profile version, and each parent link of a record under ``parent_type``,
    the parent's value (#879), which the engine sets whatever is sent.

    Args:
        client: The client holding the open dataset.
        schema: The record's entity schema.
        values: The form's values, updated in place.
        parent_type: The type the record sits under, if any.
        parent_data: The parent's values; without them a link keeps the value
            the record holds.

    Returns:
        The names of the fields shown as *(auto)*.
    """
    auto: set[str] = set()
    if "miappe_version" in schema.all_field_names:
        values["miappe_version"] = client.version
        auto.add("miappe_version")
    if parent_type:
        for link, target in client.parent_links(schema.name, parent_type).items():
            if parent_data and parent_data.get(target) not in (None, ""):
                values[link] = parent_data[target]
            auto.add(link)
    return auto


def is_nested_field(field: dict[str, Any]) -> bool:
    """Check if a field dict represents a nested entity (list of entities or single entity).

    This function operates on field dicts from get_field_data(). For FieldSpec
    objects, use the is_nested() method directly.

    Args:
        field: Field dict with 'type' and optionally 'items' keys.

    Returns:
        True if the field contains nested entities, False otherwise.
    """
    if field["type"] == "entity":
        return True
    if field["type"] == "list":
        items = field.get("items")
        if items and items not in PRIMITIVE_TYPES:
            return True
    return False


def row_values(row: dict[str, Any]) -> dict[str, Any]:
    """The values a table row holds: no bookkeeping keys, no blank cells.

    A row is added with every cell blank, and a blank cell is an absent value.
    Save and Validate both read a row through here, so Validate does not check
    a cell Save drops (#668).

    A row's own rows (a Study row's ObservationUnit rows) are rows too, and are
    read the same way, and a row inside a row left with no value is absent, as
    a blank row of the table is when it is saved. Kept as added, a
    unit row's blank cells reached the Study model, which refused the Study
    (#844).
    """
    return {
        key: _cell_value(value)
        for key, value in row.items()
        if not key.startswith("_") and value not in (None, "")
    }


def _cell_value(value: Any) -> Any:
    """A cell's value, with the rows inside it read through `row_values`."""
    if isinstance(value, dict):
        return row_values(value)
    if isinstance(value, list):
        items = [row_values(item) if isinstance(item, dict) else item for item in value]
        return [item for item in items if item != {}]
    return value


def form_value(raw: str, field_type: str | None, items: str | None = None) -> Any:
    """The value a submitted form field holds, typed by its field.

    The one reading of a submitted value, for the entity form, the row forms
    and the hub's forms alike.

    Args:
        raw: The field's value as the browser submitted it.
        field_type: The field's type in the profile, if known.
        items: The type of the field's items, for a ``list``.

    Returns:
        None for a blank value. A number that does not parse is kept as typed,
        so the model reports it on its field; left out, an edit erased the
        stored value (#833). Any other value is kept as submitted.
    """
    if raw == "":
        return None
    if field_type == "integer":
        with contextlib.suppress(ValueError):
            return int(raw)
        return raw
    if field_type == "float":
        with contextlib.suppress(ValueError):
            return float(raw)
        return raw
    if field_type == "boolean":
        return raw.lower() in ("true", "1", "yes", "on")
    if field_type == "list" and items in PRIMITIVE_TYPES:
        return [line.strip() for line in raw.split("\n") if line.strip()]
    return raw


def cell_value(raw: str, field_type: str | None, items: str | None = None) -> Any:
    """The value typed into a table cell, typed by its field.

    As `form_value`, except that a list of plain values is typed as its values
    separated by commas, as in a workbook cell (:mod:`metaseed.cell_text`),
    where the form's box holds one value per line.

    Args:
        raw: The cell's text as the browser submitted it.
        field_type: The field's type in the profile, if known.
        items: The type of the field's items, for a ``list``.

    Returns:
        The typed value, or None for a blank cell.
    """
    if field_type is not None and holds_plain_list(field_type, items):
        return split_list(raw) or None
    return form_value(raw, field_type, items)


def collect_form_values(
    form_data: dict[str, Any], schema: EntitySchema
) -> dict[str, Any]:
    """Collect form values into a dictionary, each read by `form_value`."""
    values: dict[str, Any] = {}
    for info in schema.fields:
        raw = form_data.get(info.name)
        if raw is None:
            continue
        value = form_value(str(raw), info.type, info.items)
        if value is not None:
            values[info.name] = value
    return values


def field_errors_from_validation(e: ValidationError) -> dict[str, str]:
    """Map each field to its first validation message, for inline highlighting.

    Keyed by the top-level field name (the first part of the error's dotted
    ``field``) so a form can mark exactly the offending fields rather than only
    showing a summary. Keeps the first message per field.
    """
    result: dict[str, str] = {}
    for err in e.errors:
        top = str(err.get("field") or "").split(".")[0]
        if top:
            result.setdefault(top, err.get("message") or "Invalid value")
    return result


def format_validation_errors(e: ValidationError) -> str:
    """Format validation errors for display with user-friendly messages."""
    friendly_messages = []
    for err in e.errors:
        field = str(err.get("field") or "")
        msg = str(err.get("message") or "")

        # Make common error messages more user-friendly
        if "pattern" in msg.lower() and "email" in field.lower():
            msg = "Invalid email format"
        elif "pattern" in msg.lower() and (
            "date" in field.lower() or "date" in msg.lower()
        ):
            msg = "Invalid date format (use YYYY-MM-DD)"
        elif "pattern" in msg.lower() and "orcid" in field.lower():
            msg = "Invalid ORCID format (use XXXX-XXXX-XXXX-XXXX)"
        elif "pattern" in msg.lower():
            msg = "Invalid format"
        elif "required" in msg.lower():
            msg = "This field is required"

        friendly_messages.append(f"{field}: {msg}")

    return "; ".join(friendly_messages)


def missing_required_fields(schema: EntitySchema, record: dict[str, Any]) -> list[str]:
    """Return the profile-required fields this entity has not filled in yet.

    Required no longer stops an entity being built, so a missing value raises
    nothing to report. The guidance still has to reach the user, and this is
    where it comes from.

    Args:
        schema: The entity type's schema.
        record: The values as checked, with the model's defaults filled in
            (``MetaseedClient.check_data``).

    Returns:
        The names of required fields with no value, in the profile's order.
    """
    return [
        name
        for name in schema.required_fields
        if record.get(name) in (None, "", [], {})
    ]


def format_missing_required(names: list[str]) -> str:
    """Format missing required field names the way validation errors read.

    Args:
        names: Field names with no value.

    Returns:
        A semicolon-separated string, empty when nothing is missing.
    """
    return "; ".join(f"{name}: This field is required" for name in names)
