"""Stacked asymmetric errors (166.0 with +6.4 above and −4.4 below) and a column printed half
a row low are rebuilt into the right rows."""
from __future__ import annotations

from paperaudit.extract.pdf import Word
from paperaudit.extract.tables import build_table


def _w(text: str, x0: float, top: float, size: float, w: float | None = None) -> Word:
    width = w if w is not None else 0.55 * size * len(text)
    return Word(text=text, page=1, bbox=(x0, top, x0 + width, top + size), font="F",
                size=size, upright=True)


def _value(x: float, top: float, base: str, up: str, down: str) -> list[Word]:
    b = _w(base, x, top, 6.4)
    return [b, _w(up, b.bbox[2] + 0.2, top - 1.6, 4.5), _w(down, b.bbox[2] + 0.2, top + 3.0, 4.5)]


def _table(offset: bool) -> list[Word]:
    words = [_w("Alloy", 40, 100, 6.4), _w("TYS", 120, 100, 6.4), _w("UTS", 200, 100, 6.4),
             _w("FEL", 280, 100, 6.4)]
    data = [("A", "166.0", "236.2", "17.3"), ("B", "159.4", "273.0", "19.2"),
            ("C", "177.6", "243.1", "19.1"), ("D", "193.0", "252.3", "25.9"),
            ("E", "165.3", "242.0", "31.5")]
    for k, (key, a, b, fel) in enumerate(data):
        top = 115 + 10 * k
        words.append(_w(key, 40, top, 6.4))
        words += _value(120, top, a, "+6.4", "−4.4") + _value(200, top, b, "+2.2", "−2.0")
        fel_top = top + 5 if offset and 0 < k < len(data) - 1 else top
        words += _value(280, fel_top, fel, "+2.5", "−2.6")
    return words


def test_stacked_scripts_stay_with_their_value() -> None:
    t = build_table(_table(offset=False), "Table 2", "Table 2. Synthetic.", 1)
    assert [r.key for r in t.rows] == ["A", "B", "C", "D", "E"]
    c = t.rows[1].cells[1]
    assert c.status == "ok" and str(c.value) == "159.4"
    assert any("asymmetric" in n for n in c.notes)


def test_half_row_offset_column_is_lifted() -> None:
    t = build_table(_table(offset=True), "Table 2", "Table 2. Synthetic.", 1)
    assert [r.key for r in t.rows] == ["A", "B", "C", "D", "E"]
    assert [str(r.cells[3].value) for r in t.rows] == ["17.3", "19.2", "19.1", "25.9", "31.5"]
    assert any("half a row" in n for n in t.rows[2].cells[3].notes)


def test_thousands_ambiguous_when_document_uses_decimal_commas() -> None:
    from test_table_detectors import mk

    from paperaudit.extract.tables import _apply_decimal_comma, _document_decimal_comma

    eu = mk(["k", "a", "b"], [["A", "3,14", "2,7"], ["B", "1,5", "0,25"]])
    _apply_decimal_comma(eu)
    thou = mk(["k", "n"], [["A", "1,234"], ["B", "2,500"]])
    for c in (thou.rows[0].cells[1], thou.rows[1].cells[1]):
        c.status = "ok"
    _document_decimal_comma([eu, thou])
    assert all(r.cells[1].status == "extraction_uncertain" for r in thou.rows)
    assert all(r.cells[1].status == "ok" for r in eu.rows)
    alone = mk(["k", "n"], [["A", "1,234"]])
    alone.rows[0].cells[1].status = "ok"
    _document_decimal_comma([alone])
    assert alone.rows[0].cells[1].status == "ok"
