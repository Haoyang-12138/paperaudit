"""Superscript exponents set as separate smaller, raised words are joined to their base."""
from __future__ import annotations

from paperaudit.extract.numparse import parse_number
from paperaudit.extract.pdf import Word, join_superscript_exponents


def _w(text: str, x0: float, x1: float, bottom: float, size: float) -> Word:
    return Word(text=text, page=1, bbox=(x0, bottom - size, x1, bottom), font="F", size=size,
                upright=True)


def test_raised_exponent_joined() -> None:
    words = [_w("2.1", 100, 112, 400, 10), _w("×", 113, 118, 400, 10),
             _w("10", 119, 129, 400, 10), _w("−13", 129.2, 138, 396, 7)]
    out = join_superscript_exponents(words)
    assert [w.text for w in out] == ["2.1", "×", "10^-13"]
    pn = parse_number("2.1 × " + out[-1].text)
    assert pn.value is not None and abs(float(pn.value) - 2.1e-13) < 1e-20


def test_same_size_or_baseline_kept_apart() -> None:
    same = [_w("10", 100, 110, 400, 10), _w("13", 112, 122, 400, 10)]       # "10 13"
    assert [w.text for w in join_superscript_exponents(same)] == ["10", "13"]
    sub = [_w("10", 100, 110, 400, 10), _w("2", 110.3, 114, 402, 7)]        # subscript
    assert [w.text for w in join_superscript_exponents(sub)] == ["10", "2"]
    far = [_w("10", 100, 110, 400, 10), _w("3", 130, 134, 396, 7)]          # a footnote mark
    assert [w.text for w in join_superscript_exponents(far)] == ["10", "3"]
    ref = [_w("110", 100, 115, 400, 10), _w("3", 115.2, 119, 396, 7)]       # "110³" no base 10
    assert [w.text for w in join_superscript_exponents(ref)] == ["110", "3"]


def test_split_scientific_cells_marked_uncertain() -> None:
    from test_table_detectors import mk

    from paperaudit.extract.tables import _split_exponents

    t = mk(["Metric", "k=4", "e", "k=5", "e2"],
           [["r", "0.9853", "", "0.9886", ""], ["(cont.)", "×", "(cid:0) 4", "×", "(cid:0) 4"],
            ["MSE", "2.627", "10", "2.319", "10"], ["MAE", "0.954 10", "", "1.3", ""]])
    t.rows[3].cells[1].status = "ok"
    from decimal import Decimal
    t.rows[3].cells[1].value = Decimal("0.954")
    _split_exponents(t)
    st = {(r.key, j): c.status for r in t.rows for j, c in enumerate(r.cells)}
    assert st[("MSE", 1)] == st[("MSE", 3)] == "extraction_uncertain"
    assert st[("MAE", 1)] == "extraction_uncertain"
    assert st[("r", 1)] == "ok"        # no "10" after it
