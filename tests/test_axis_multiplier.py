"""Axis multipliers (offset text such as '×10³' above the y axis) scale a linear axis."""
from __future__ import annotations

import pytest

from paperaudit.extract.curves import _axis
from paperaudit.extract.pdf import Char

BOX = (100.0, 100.0, 300.0, 300.0)   # x0, top, x1, bottom


def _word(text: str, x: float, y: float, size: float = 8.0) -> list[Char]:
    out, cx = [], x
    for ch in text:
        out.append(Char(text=ch, page=1, bbox=(cx, y, cx + 0.55 * size, y + size), size=size))
        cx += 0.55 * size
    return out


def _y_labels() -> list[Char]:
    chars: list[Char] = []
    for v, ypos in (("0", 300), ("1", 200), ("2", 100)):
        chars += _word(v, 90, ypos - 4)
    return chars


def _sup(text: str, x: float, y: float) -> list[Char]:
    return _word(text, x, y, size=5.0)


def test_multiplier_scales_y_axis() -> None:
    chars = _y_labels() + _word("×10", 100, 84) + _sup("3", 116.5, 82)
    ax = _axis("y", BOX, chars, [])
    assert ax.scale == "linear"
    assert ax.value(200) == pytest.approx(1000, rel=1e-6)
    assert any("multiplier" in n for n in ax.notes)


def test_flat_exponent_multiplier() -> None:
    chars = _y_labels() + _word("1e−3", 100, 84)
    ax = _axis("y", BOX, chars, [])
    assert ax.value(100) == pytest.approx(0.002, rel=1e-6)


def test_no_multiplier_leaves_axis() -> None:
    ax = _axis("y", BOX, _y_labels(), [])
    assert ax.value(200) == pytest.approx(1, rel=1e-6)
    assert not any("multiplier" in n for n in ax.notes)


def test_tick_label_with_mantissa_is_not_a_multiplier() -> None:
    # a caption-like '2×10' above the axis with a mantissa is a value, not offset text
    chars = _y_labels() + _word("2×10", 100, 84) + _sup("3", 122, 82)
    ax = _axis("y", BOX, chars, [])
    assert ax.value(200) == pytest.approx(1, rel=1e-6)
