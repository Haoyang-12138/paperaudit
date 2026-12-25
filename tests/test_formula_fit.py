"""pattern.formula_fit: known-positive and known-negative synthetic fixtures."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.formula_fit import PatternFormulaFit

T = ["20", "50", "80", "110", "140", "170", "200"]


def _run(cols: list[str], *columns: list[str], caption: str = "Table 1. Synthetic.") -> object:
    rows = [list(r) for r in zip(*columns, strict=True)]
    return execute(PatternFormulaFit(), ctx(mk(cols, rows, caption=caption)))


def test_measured_column_exactly_on_a_line_is_found() -> None:
    y = [f"{1.237 + 0.0412 * float(t):.4f}" for t in T]
    r = _run(["Case", "T (K)", "R (Ω)"], [f"s{i}" for i in range(7)], T, y)
    assert r.n_tested == 1 and len(r.findings) == 1
    assert r.findings[0].status.value == "candidate" and "line" in r.findings[0].observed


def test_exact_parabola_is_found_and_noisy_data_is_not() -> None:
    y = [f"{3.105 + 0.0021 * float(t) + 0.000137 * float(t) ** 2:.4f}" for t in T]
    r = _run(["Case", "T (K)", "E (GPa)"], [f"s{i}" for i in range(7)], T, y)
    assert len(r.findings) == 1 and "parabola" in r.findings[0].observed
    noisy = ["2.0611", "3.3021", "4.5874", "5.7302", "7.0429", "8.2117", "9.4851"]
    r = _run(["Case", "T (K)", "R (Ω)"], [f"s{i}" for i in range(7)], T, noisy)
    assert r.n_tested == 1 and r.findings == []


def test_computed_column_is_benign_and_index_axis_not_tested() -> None:
    y = [f"{1.237 + 0.0412 * float(t):.4f}" for t in T]
    r = _run(["Case", "T (K)", "R theory (Ω)"], [f"s{i}" for i in range(7)], T, y)
    assert len(r.findings) == 1 and r.findings[0].status.value == "explained_benign"
    r = _run(["Case", "No.", "R (Ω)"], [f"s{i}" for i in range(7)],
             [str(i) for i in range(1, 8)], y)
    assert r.n_tested == 0
