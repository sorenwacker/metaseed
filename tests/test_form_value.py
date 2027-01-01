"""The one reading of a submitted form value (``metaseed.forms.form_value``).

The entity form, the row forms and the hub read submitted values through it; the
row forms had a copy of their own until #912.
"""

from metaseed.forms import cell_value, form_value


class TestFormValue:
    """Tests for form_value."""

    def test_blank_value_is_dropped(self) -> None:
        """A blank string is dropped (returns None)."""
        assert form_value("", "string") is None

    def test_integer_zero_is_preserved(self) -> None:
        """Numeric zero must survive coercion, not be treated as blank."""
        assert form_value("0", "integer") == 0

    def test_float_zero_is_preserved(self) -> None:
        """Float zero must survive coercion."""
        assert form_value("0.0", "float") == 0.0

    def test_integer_value_is_typed(self) -> None:
        """An integer field value is coerced to int."""
        assert form_value("42", "integer") == 42

    def test_float_value_is_typed(self) -> None:
        """A float field value is coerced to float."""
        assert form_value("1.5", "float") == 1.5

    def test_non_numeric_integer_left_as_string(self) -> None:
        """An unparseable integer is left untouched rather than dropped."""
        assert form_value("abc", "integer") == "abc"

    def test_string_value_passthrough(self) -> None:
        """A string field value passes through unchanged."""
        assert form_value("hello", "string") == "hello"

    def test_unknown_type_passthrough(self) -> None:
        """An unknown field type passes the raw value through."""
        assert form_value("text", None) == "text"

    def test_boolean_true(self) -> None:
        """The values a check box or a Yes choice submits read as True."""
        assert form_value("true", "boolean") is True
        assert form_value("1", "boolean") is True
        assert form_value("yes", "boolean") is True
        assert form_value("True", "boolean") is True
        assert form_value("on", "boolean") is True

    def test_boolean_false(self) -> None:
        """Any other value of a boolean field reads as False."""
        assert form_value("false", "boolean") is False
        assert form_value("0", "boolean") is False
        assert form_value("no", "boolean") is False

    def test_a_list_of_plain_values_is_one_per_line(self) -> None:
        """A list of plain values is split into its lines, blank lines left out."""
        assert form_value("block\n\nplot\n", "list", "string") == ["block", "plot"]

    def test_a_date_stays_as_submitted(self) -> None:
        """A date, a datetime or a URI is kept as the browser submitted it."""
        assert form_value("2024-01-15", "date") == "2024-01-15"
        assert form_value("https://example.org", "uri") == "https://example.org"


class TestCellValue:
    """A table cell holds a list of plain values separated by commas."""

    def test_a_list_cell_is_split_at_commas(self) -> None:
        assert cell_value("block, plot", "list", "string") == ["block", "plot"]

    def test_a_blank_list_cell_is_absent(self) -> None:
        assert cell_value(" , ", "list", "string") is None

    def test_any_other_cell_reads_as_a_form_value(self) -> None:
        assert cell_value("0", "integer") == 0
