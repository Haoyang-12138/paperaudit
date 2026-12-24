"""EXT-05 / DET-07: caret powers of ten, flattened superscripts, decimal commas."""
from __future__ import annotations

from decimal import Decimal

from paperaudit.extract.numparse import find_numbers, parse_number, uses_decimal_comma


def test_bare_caret_power_of_ten() -> None:
    for text, val in (("ratio 10^-13 at 1 s", Decimal("1E-13")), ("10**6 shots", Decimal("1E6")),
                      ("10⁻¹³", Decimal("1E-13"))):
        n = find_numbers(text)[0]
        assert n.value == val and "bare_power_of_ten" in n.notes, text


def test_flattened_superscript_is_noted() -> None:
    n = parse_number("2.5 × 10−13")
    assert n.value == Decimal("2.5E-13") and "flattened_exponent" in n.notes
    assert "flattened_exponent" not in parse_number("2.5 × 10^-13").notes


def test_decimal_comma_detection_and_parsing() -> None:
    assert uses_decimal_comma(["3,14", "2,71", "0,5"])
    assert not uses_decimal_comma(["1,234", "5,678"])          # thousands separators
    assert not uses_decimal_comma(["3,14", "2.71"])            # mixed: undecided, keep
    p = parse_number("3,14", decimal_comma=True)
    assert p.value == Decimal("3.14") and p.decimals == 2 and "decimal_comma" in p.notes
    assert parse_number("1,234").value == Decimal(1234)      # default unchanged
