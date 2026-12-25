"""domain.run_statistics and domain.tdev_mdev: synthetic known-positive and known-negative."""
from __future__ import annotations

import math

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.run_stats import RunStatistics, TdevMdev


def _rs(cols: list[str], rows: list[list[str]]) -> tuple[int, list[str]]:
    r = execute(RunStatistics(), ctx(mk(cols, rows)))
    return r.n_tested, [f.observed for f in r.findings]


COLS = ["Function", "Best", "Mean", "Worst", "Std"]


def test_consistent_run_summaries_pass() -> None:
    rows = [["F1", "0.12", "0.30", "0.55", "0.11"], ["F2", "1.00", "1.00", "1.00", "0.00"],
            ["F3", "9.5", "7.1", "3.2", "1.9"]]          # maximisation: best above worst
    assert _rs(COLS, rows) == (3, [])


def test_mean_outside_range_and_zero_spread() -> None:
    rows = [["F1", "0.12", "0.80", "0.55", "0.11"], ["F2", "1.00", "1.00", "1.00", "0.30"],
            ["F3", "2.0", "3.0", "4.0", "0.00"]]
    n, f = _rs(COLS, rows)
    assert n == 3 and len(f) == 3
    assert "mean lies outside" in f[0] and "standard deviation is not zero" in f[1]
    assert "printed as zero but best and worst differ" in f[2]


def test_two_methods_per_row_and_stats_as_rows() -> None:
    cols = ["F", "Best", "Mean", "Std", "Best", "Mean", "Std"]
    n, f = _rs(cols, [["F1", "1.0", "2.0", "0.5", "3.0", "3.5", "0.2"]])
    assert n == 0 and f == []      # no worst: two of three relations need it, not tested
    rows = [["F1 Best", "1.0", "2.0"], ["Mean", "2.0", "1.5"], ["Worst", "3.0", "4.0"],
            ["Std", "0.4", "0.9"]]
    n, f = _rs(["Stat", "Method A", "Method B"], rows)
    assert n == 2 and len(f) == 1 and "Method B" in f[0]


def test_average_ranks() -> None:
    cols = ["Item", "A", "B", "C", "D"]
    assert _rs(cols, [["Friedman rank", "1.50", "2.25", "3.00", "3.25"]]) == (1, [])
    n, f = _rs(cols, [["Average rank", "1.50", "2.25", "3.00", "2.25"]])
    assert n == 1 and "sum to" in f[0]


def _td(rows: list[list[str]]) -> tuple[int, list[str]]:
    r = execute(TdevMdev(), ctx(mk(["τ (s)", "MDEV", "TDEV (ps)"], rows)))
    return r.n_tested, [f.observed for f in r.findings]


def _row(tau: float, mdev: float, bad: float = 1.0) -> list[str]:
    tdev_ps = tau * mdev / math.sqrt(3) * 1e12 * bad
    return [f"{tau:g}", f"{mdev:.3e}", f"{tdev_ps:.3g}"]


def test_tdev_matches_mdev_in_ps() -> None:
    rows = [_row(1, 2.1e-12), _row(10, 7.4e-13), _row(100, 3.0e-13), _row(1000, 1.6e-13)]
    assert _td(rows) == (4, [])


def test_tdev_row_off() -> None:
    rows = [_row(1, 2.1e-12), _row(10, 7.4e-13), _row(100, 3.0e-13, bad=1.6),
            _row(1000, 1.6e-13)]
    n, f = _td(rows)
    assert n == 4 and len(f) == 1 and "'" in f[0] and "1.6" in f[0]
