"""Tests for UI helper functions."""

import pytest

from metaseed.api import EntitySchema, FieldInfo, MetaseedClient, ValidationError
from metaseed.session.state import AppState, NestedEditContext
from metaseed.ui.helpers import (
    build_breadcrumb,
    collect_form_values,
    format_validation_errors,
    get_field_data,
    get_items_store,
    is_nested_field,
)
from metaseed.web.tables import table_columns, table_rows


def _schema(
    *names: str, type_: str = "string", items: str | None = None
) -> EntitySchema:
    """A schema whose fields all have one type, for the form-value conversions."""
    return EntitySchema(
        name="Thing",
        description="",
        ontology_term=None,
        fields=tuple(
            FieldInfo(name=name, type=type_, required=False, items=items)
            for name in names
        ),
        required_fields=(),
        optional_fields=names,
    )


class TestIsNestedField:
    """Tests for is_nested_field function."""

    def test_entity_type_is_nested(self):
        """Entity type fields are nested."""
        field = {"type": "entity", "items": "Person"}
        assert is_nested_field(field) is True

    def test_list_of_entities_is_nested(self):
        """List of entity types are nested."""
        field = {"type": "list", "items": "Study"}
        assert is_nested_field(field) is True

    def test_list_of_strings_not_nested(self):
        """List of strings is not nested."""
        field = {"type": "list", "items": "string"}
        assert is_nested_field(field) is False

    def test_list_of_ints_not_nested(self):
        """List of ints is not nested."""
        field = {"type": "list", "items": "int"}
        assert is_nested_field(field) is False

    def test_string_type_not_nested(self):
        """String type is not nested."""
        field = {"type": "string"}
        assert is_nested_field(field) is False

    def test_list_without_items_not_nested(self):
        """List without items specified is not nested."""
        field = {"type": "list"}
        assert is_nested_field(field) is False


class TestCollectFormValues:
    """Tests for collect_form_values function."""

    @pytest.fixture
    def investigation(self) -> EntitySchema:
        """MIAPPE's Investigation schema."""
        return MetaseedClient("miappe").get_entity_schema("Investigation")

    def test_collect_string_value(self, investigation):
        """Collect string values."""
        form_data = {"unique_id": "TEST-001", "title": "Test Title"}
        values = collect_form_values(form_data, investigation)
        assert values["unique_id"] == "TEST-001"
        assert values["title"] == "Test Title"

    def test_skip_empty_values(self, investigation):
        """Skip empty string values."""
        form_data = {"unique_id": "TEST-001", "title": "", "description": None}
        values = collect_form_values(form_data, investigation)
        assert "title" not in values
        assert "description" not in values

    def test_convert_integer_value(self):
        """Convert integer values."""
        schema = _schema("count", type_="integer")

        form_data = {"count": "42"}
        values = collect_form_values(form_data, schema)
        assert values["count"] == 42

    def test_an_unreadable_integer_is_kept_as_typed(self):
        """Dropped, it erased the stored value on an edit (#833); kept, the
        model reports it."""
        schema = _schema("count", type_="integer")

        form_data = {"count": "not-a-number"}
        values = collect_form_values(form_data, schema)
        assert values["count"] == "not-a-number"

    def test_convert_float_value(self):
        """Convert float values."""
        schema = _schema("latitude", type_="float")

        form_data = {"latitude": "51.5074"}
        values = collect_form_values(form_data, schema)
        assert values["latitude"] == 51.5074

    def test_an_unreadable_float_is_kept_as_typed(self):
        """As for an integer (#833)."""
        schema = _schema("latitude", type_="float")

        form_data = {"latitude": "invalid"}
        values = collect_form_values(form_data, schema)
        assert values["latitude"] == "invalid"

    def test_convert_boolean_true(self):
        """Convert boolean true values."""
        schema = _schema("active", type_="boolean")

        for true_value in ["true", "1", "yes", "on", "TRUE", "Yes"]:
            form_data = {"active": true_value}
            values = collect_form_values(form_data, schema)
            assert values["active"] is True

    def test_convert_boolean_false(self):
        """Convert boolean false values."""
        schema = _schema("active", type_="boolean")

        form_data = {"active": "false"}
        values = collect_form_values(form_data, schema)
        assert values["active"] is False

    def test_convert_string_list(self):
        """Convert newline-separated string list."""
        schema = _schema("tags", type_="list", items="string")

        form_data = {"tags": "tag1\ntag2\n\ntag3"}
        values = collect_form_values(form_data, schema)
        assert values["tags"] == ["tag1", "tag2", "tag3"]

    @pytest.mark.parametrize(
        ("items", "text", "expected"),
        [
            (
                "uri",
                "https://example.org/a\n\nhttps://example.org/b\n",
                ["https://example.org/a", "https://example.org/b"],
            ),
            ("date", "2024-01-01\n2024-02-01", ["2024-01-01", "2024-02-01"]),
        ],
    )
    def test_a_list_of_any_value_type_is_split_per_line(self, items, text, expected):
        """A list of IRIs or dates arrives from the same one-per-line text box as a
        list of strings; submitting it as one string failed validation."""
        schema = _schema("values", type_="list", items=items)

        values = collect_form_values({"values": text}, schema)
        assert values["values"] == expected


class TestFormatValidationErrors:
    """Tests for format_validation_errors function."""

    def test_format_required_error(self):
        """Format required field error."""

        error = ValidationError(
            [{"field": "name", "message": "Field required", "rule": "missing"}]
        )

        result = format_validation_errors(error)
        assert "name" in result
        assert "required" in result.lower()

    def test_format_email_pattern_error(self):
        """Format email pattern error with friendly message."""
        # Simulate an email validation error
        error = ValidationError(
            [
                {
                    "field": "email",
                    "message": "String should match pattern",
                    "rule": "string_pattern_mismatch",
                }
            ]
        )
        result = format_validation_errors(error)
        assert "Invalid email format" in result

    def test_format_date_pattern_error(self):
        """Format date pattern error with friendly message."""
        error = ValidationError(
            [
                {
                    "field": "start_date",
                    "message": "String should match pattern",
                    "rule": "string_pattern_mismatch",
                }
            ]
        )
        result = format_validation_errors(error)
        assert "Invalid date format" in result

    def test_format_orcid_pattern_error(self):
        """Format ORCID pattern error with friendly message."""
        error = ValidationError(
            [
                {
                    "field": "orcid",
                    "message": "String should match pattern",
                    "rule": "string_pattern_mismatch",
                }
            ]
        )
        result = format_validation_errors(error)
        assert "Invalid ORCID format" in result

    def test_format_generic_pattern_error(self):
        """Format generic pattern error."""
        error = ValidationError(
            [
                {
                    "field": "some_field",
                    "message": "String should match pattern xyz",
                    "rule": "string_pattern_mismatch",
                }
            ]
        )
        result = format_validation_errors(error)
        assert "Invalid format" in result


class TestTableColumnNames:
    """The column names of table_columns."""

    def test_get_columns_for_entity(self):
        """Get columns for a known entity type."""
        client = MetaseedClient("miappe")
        columns = table_columns(client, "Study")["columns"]
        assert "unique_id" in columns
        assert "title" in columns
        # Nested fields should be excluded
        assert "persons" not in columns

    def test_get_columns_for_unknown_entity(self):
        """Get default columns for unknown entity type."""
        client = MetaseedClient("miappe")
        columns = table_columns(client, "UnknownEntity")["columns"]
        assert columns == ["value"]


class TestCleanItemForChildEntity:
    """Tests for _clean_item_for_child_entity."""

    def test_preserves_falsy_but_meaningful_values(self):
        """Integer 0 and boolean False must survive cleaning."""
        from metaseed.ui.helpers.validation import _clean_item_for_child_entity

        item = {"count": 0, "active": False, "label": "x", "_meta": "skip"}
        cleaned = _clean_item_for_child_entity(
            item, _schema("count", "active", "label"), {}
        )

        assert cleaned == {"count": 0, "active": False, "label": "x"}

    def test_drops_none_and_empty_string(self):
        """None and empty string are still removed."""
        from metaseed.ui.helpers.validation import _clean_item_for_child_entity

        item = {"count": None, "active": "", "label": "x"}
        cleaned = _clean_item_for_child_entity(
            item, _schema("count", "active", "label"), {}
        )

        assert cleaned == {"label": "x"}


class TestTableColumns:
    """Tests for table_columns function."""

    def test_get_info_for_entity(self):
        """Get column info for a known entity type."""
        client = MetaseedClient("miappe")
        info = table_columns(client, "Study")

        assert "columns" in info
        assert "column_types" in info
        assert "column_constraints" in info
        assert "required_columns" in info
        assert "has_nested_children" in info

        assert "unique_id" in info["columns"]
        assert "unique_id" in info["required_columns"]
        assert info["has_nested_children"] is True

    def test_get_info_for_unknown_entity(self):
        """Get default info for unknown entity type."""
        client = MetaseedClient("miappe")
        info = table_columns(client, "UnknownEntity")

        assert info["columns"] == ["value"]
        assert info["column_types"] == {"value": "string"}
        assert info["has_nested_children"] is False

    def test_unknown_entity_fallback_includes_all_keys(self):
        """Fallback returns the same keys as the success path (callers index them)."""
        client = MetaseedClient("miappe")
        known = table_columns(client, "Study")
        unknown = table_columns(client, "UnknownEntity")

        assert set(unknown.keys()) == set(known.keys())
        assert unknown["column_ontologies"] == {}


class TestGetItemsStore:
    """Tests for get_items_store function."""

    def test_get_items_from_current_nested(self):
        """Get items from current_nested_items when no nested context."""
        state = AppState()
        state.current_nested_items = {"studies": [{"title": "Study 1"}]}

        items_store, items = get_items_store(state, "Investigation", "studies")

        assert items_store is state.current_nested_items
        assert items == [{"title": "Study 1"}]

    def test_get_items_creates_empty_list(self):
        """Creates empty list if field not in store."""
        state = AppState()
        state.current_nested_items = {}

        items_store, items = get_items_store(state, "Investigation", "studies")

        assert items == []
        assert "studies" in items_store

    def test_get_items_from_nested_context(self):
        """Get items from nested context when editing nested entity."""
        state = AppState()
        context = NestedEditContext(
            field_name="persons",
            row_idx=0,
            entity_type="Study",
            parent_entity_type="Investigation",
            nested_items={"contacts": [{"name": "John"}]},
        )
        state.nested_edit_stack.append(context)

        items_store, items = get_items_store(state, "Study", "contacts")

        assert items_store is context.nested_items
        assert items == [{"name": "John"}]


class TestTableRows:
    """Tests for table_rows function."""

    def test_format_dict_items(self):
        """Format dictionary items."""
        items = [{"name": "Item 1"}, {"name": "Item 2"}]
        rows = table_rows(items)

        assert len(rows) == 2
        assert rows[0]["name"] == "Item 1"
        assert rows[0]["_idx"] == 0
        assert rows[1]["_idx"] == 1

    def test_format_model_items(self):
        """Format Pydantic model items."""
        study = MetaseedClient("miappe").get_model("Study")(
            unique_id="STU-001", title="Test Study", investigation_id="INV-001"
        )
        items = [study]

        rows = table_rows(items)

        assert len(rows) == 1
        assert rows[0]["unique_id"] == "STU-001"
        assert rows[0]["_idx"] == 0

    def test_format_string_items(self):
        """Format string items as value dict."""
        items = ["item1", "item2"]
        rows = table_rows(items)

        assert len(rows) == 2
        assert rows[0]["value"] == "item1"
        assert rows[0]["_idx"] == 0


class TestBuildBreadcrumb:
    """Tests for build_breadcrumb function."""

    def test_empty_breadcrumb(self):
        """Empty breadcrumb when not editing."""
        state = AppState()
        breadcrumb = build_breadcrumb(state)
        assert breadcrumb == []

    def test_breadcrumb_with_root_entity(self):
        """Breadcrumb includes root entity.

        By convention, the first field (unique_id for Investigation) is used as label.
        """
        state = AppState()
        node = state.add_node(
            "Investigation", {"unique_id": "INV-001", "title": "Test Investigation"}
        )
        state.editing_node_id = node.id

        breadcrumb = build_breadcrumb(state)

        assert len(breadcrumb) == 1
        # A crumb names the type and the thing. It read "INV-001" here while
        # the edit form read "Investigation: INV-001" for the same entity.
        assert breadcrumb[0]["label"] == "Investigation: INV-001"
        assert breadcrumb[0]["entity_type"] == "Investigation"

    def test_breadcrumb_with_nested_context(self):
        """Breadcrumb includes nested edit context.

        By convention, the first field (unique_id) is used as label.
        """
        state = AppState()
        node = state.add_node(
            "Investigation", {"unique_id": "INV-001", "title": "Root"}
        )
        state.editing_node_id = node.id

        # Add nested items and context
        # Study's first field is unique_id, but we provide title for display
        state.current_nested_items = {
            "studies": [{"unique_id": "STUDY-001", "title": "Nested Study"}]
        }
        context = NestedEditContext(
            field_name="studies",
            row_idx=0,
            entity_type="Study",
            parent_entity_type="Investigation",
        )
        state.nested_edit_stack.append(context)

        breadcrumb = build_breadcrumb(state)

        assert len(breadcrumb) == 2
        # Every crumb reads the same way, whichever builder drew it.
        assert breadcrumb[0]["label"] == "Investigation: INV-001"
        assert breadcrumb[1]["label"] == "Study: STUDY-001"

    def test_breadcrumb_missing_node(self):
        """Breadcrumb handles missing node gracefully."""
        state = AppState()
        state.editing_node_id = "nonexistent-id"

        breadcrumb = build_breadcrumb(state)

        # Should not include the missing node
        assert len(breadcrumb) == 0


class TestGetFieldData:
    """Tests for get_field_data function."""

    def test_get_field_data(self):
        """Get field data from a schema."""
        fields = get_field_data(
            MetaseedClient("miappe").get_entity_schema("Investigation")
        )

        assert len(fields) > 0
        # Check structure of field data
        field = fields[0]
        assert "name" in field
        assert "type" in field
        assert "required" in field
        assert "description" in field


class TestParentIdFields:
    """Tests for parent ID field detection."""

    def test_person_investigation_id_detected(self) -> None:
        """Person.investigation_id should be detected as parent ref field."""
        from metaseed.web.tables import get_parent_id_fields

        parent_fields = get_parent_id_fields(
            MetaseedClient("isa", "1.0"), "Person", "Investigation"
        )

        assert "investigation_id" in parent_fields
        assert parent_fields["investigation_id"] == "identifier"

    def test_person_study_id_detected(self) -> None:
        """Person.study_id should be detected as parent ref field."""
        from metaseed.web.tables import get_parent_id_fields

        parent_fields = get_parent_id_fields(
            MetaseedClient("isa", "1.0"), "Person", "Study"
        )

        assert "study_id" in parent_fields
        assert parent_fields["study_id"] == "identifier"

    def test_sample_study_id_detected(self) -> None:
        """Sample.study_id should be detected as parent ref field."""
        from metaseed.web.tables import get_parent_id_fields

        parent_fields = get_parent_id_fields(
            MetaseedClient("isa", "1.0"), "Sample", "Study"
        )

        assert "study_id" in parent_fields
