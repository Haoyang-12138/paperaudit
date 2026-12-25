"""recompute.change_columns: known-positive and known-negative synthetic fixtures."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.change_columns import RecomputeChangeColumns

COLS = ["Case", "Baseline (s)", "Ours (s)", "Improvement (%)"]


def _run(rows: list[list[str]], cols: list[str] = COLS) -> tuple[int, list[str]]:
    r = execute(RecomputeChangeColumns(), ctx(mk(cols, rows)))
    return r.n_tested, [f.observed for f in r.findings]


GOOD = [["c1", "10.0", "8.0", "20.0"], ["c2", "12.5", "10.0", "20.0"],
        ["c3", "40.0", "30.0", "25.0"], ["c4", "8.0", "6.0", "25.0"]]


def test_consistent_percentage_column_passes() -> None:
    assert _run(GOOD) == (1, [])


def test_row_off_the_formula_is_found() -> None:
    bad = [*GOOD[:3], ["c4", "8.0", "6.0", "32.0"]]
    n, f = _run(bad)
    assert n == 1 and len(f) == 1 and "c4" in f[0] and "(A − B)/A × 100" in f[0]


def test_rounding_is_not_a_mismatch() -> None:
    rows = [["c1", "3.0", "2.0", "33.3"], ["c2", "3.0", "1.0", "66.7"],
            ["c3", "7.0", "6.0", "14.3"], ["c4", "9.0", "8.0", "11.1"]]
    assert _run(rows) == (1, [])


def test_difference_and_ratio_columns() -> None:
    diff = [["a", "1.50", "1.20", "0.30"], ["b", "2.00", "1.75", "0.25"],
            ["c", "3.10", "2.60", "0.50"], ["d", "4.00", "3.00", "0.90"]]
    n, f = _run(diff, ["Case", "Before", "After", "Difference"])
    assert n == 1 and len(f) == 1 and "'d'" in f[0]
    ratio = [["a", "2.0", "8.0", "4.0"], ["b", "3.0", "9.0", "3.0"], ["c", "5.0", "10.0", "2.0"]]
    assert _run(ratio, ["Case", "Serial", "Parallel", "Speed-up"]) == (1, [])


def test_unknown_formula_and_no_cue_are_not_tested() -> None:
    noise = [["c1", "10.0", "8.0", "71.0"], ["c2", "12.5", "10.0", "3.0"],
             ["c3", "40.0", "30.0", "55.0"], ["c4", "8.0", "6.0", "12.0"]]
    assert _run(noise) == (0, [])
    assert _run(GOOD, ["Case", "Baseline (s)", "Ours (s)", "Other (s)"]) == (0, [])


def test_bound_cells_are_not_recomputed() -> None:
    from paperaudit.detectors.tablekit import cell_interval
    from paperaudit.extract.tables import Cell
    for raw in ("<0.31", "≥2.0", "~0.31"):
        assert cell_interval(Cell(row=0, col=1, raw=raw, bbox=None, value=1, decimals=2)) is None
    # a bound in the change column is skipped, not reported as a mismatch
    rows = [*GOOD[:3], ["c4", "8.0", "6.0", "<32.0"]]
    assert _run(rows) == (1, [])
