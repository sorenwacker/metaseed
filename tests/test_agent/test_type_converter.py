"""`TypeConverter.convert` promises None on conversion failure — for booleans too.

`_to_boolean` never failed: any unrecognized string ('N/A', 'unknown', a typo)
became False and was stored as a real value, so the conversion-failure report
in `_extract_row` could never fire for boolean fields. Silent wrong values on
messy sources are worse than a reported failure.
"""

from __future__ import annotations

import pytest

from metaseed.extraction.core import TypeConverter


class TestBooleanConversion:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (True, True),
            (False, False),
            ("true", True),
            ("TRUE", True),
            ("1", True),
            ("yes", True),
            ("false", False),
            ("FALSE", False),
            ("0", False),
            ("no", False),
            (" true ", True),
        ],
    )
    def test_recognised_spellings_convert(self, value, expected) -> None:
        assert TypeConverter.convert(value, "boolean") is expected

    @pytest.mark.parametrize("value", ["N/A", "unknown", "FALSE_", "2", "maybe"])
    def test_unrecognised_values_fail_the_conversion(self, value) -> None:
        assert TypeConverter.convert(value, "boolean") is None


def test_a_fractional_value_is_not_an_integer() -> None:
    """``int(float('1.7'))`` stored 1 in an integer field and reported nothing;
    a failed conversion returns None, which the caller reports."""
    from metaseed.extraction.core import TypeConverter

    assert TypeConverter.convert("1.7", "integer") is None
    assert TypeConverter.convert("3.0", "integer") == 3
    assert TypeConverter.convert("12", "integer") == 12


def test_a_large_integer_keeps_its_value() -> None:
    """Converted through ``float``, 12345678901234567891 became
    12345678901234567168 with nothing reported (#833, review R082)."""
    from metaseed.extraction.core import TypeConverter

    assert (
        TypeConverter.convert("12345678901234567891", "integer") == 12345678901234567891
    )
    assert (
        TypeConverter.convert(12345678901234567891, "integer") == 12345678901234567891
    )
    assert TypeConverter.convert(" 9007199254740993 ", "integer") == 9007199254740993
    assert TypeConverter.convert("1e3", "integer") == 1000
    assert (
        TypeConverter.convert("12345678901234567891.0", "integer")
        == 12345678901234567891
    )
    assert TypeConverter.convert("1e400", "integer") == 10**400
    assert TypeConverter.convert("nan", "integer") is None
