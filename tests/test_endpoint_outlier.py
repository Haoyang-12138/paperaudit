"""pattern.sequence endpoints: known-positive and known-negative synthetic fixtures."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors.t0.patterns import PatternSequence

AX = ["20", "100", "200", "300", "400", "500"]


def _run(cols: list[str], rows: list[list[str]]) -> tuple[int, list[str]]:
    n, f = PatternSequence()._endpoints(ctx(mk(cols, rows)))
    return n, [x.observed for x in f]


def _rows(*cols: list[str]) -> list[list[str]]:
    return [list(r) for r in zip(*cols, strict=True)]


def test_first_point_off_trend_is_found() -> None:
    prop = ["4.71E-05", "2.24E-05", "2.30E-05", "2.35E-05", "2.41E-05", "2.46E-05"]
    n, f = _run(["T (K)", "k"], _rows(AX, prop))
    assert n == 1 and len(f) == 1 and "first point 4.71E-05" in f[0]


def test_last_point_off_trend_is_found() -> None:
    prop = ["10.1", "10.9", "12.0", "13.1", "13.9", "31.0"]
    n, f = _run(["T (K)", "k"], _rows(AX, prop))
    assert n == 1 and len(f) == 1 and "last point 31.0" in f[0]


def test_smooth_and_curved_columns_are_not_found() -> None:
    smooth = ["10.1", "10.9", "10.6", "11.3", "11.1", "11.8"]
    curved = ["1.0", "1.9", "4.1", "3.8", "6.2", "5.1"]       # scattered, no lone outlier
    for col in (smooth, curved):
        n, f = _run(["T (K)", "k"], _rows(AX, col))
        assert n == 1 and f == [], col


def test_total_row_index_axis_and_second_grid_are_not_found() -> None:
    # a total row at the end
    vals = ["12.1", "11.8", "12.5", "12.2", "11.9", "60.5"]
    n, f = _run(["T (K)", "k"], _rows(AX, vals))
    assert f == []
    # rows numbered 1…6 are a list, not an axis
    n, f = _run(["No.", "k"], _rows(["1", "2", "3", "4", "5", "6"],
                                     ["10.1", "10.9", "12.0", "13.1", "13.9", "31.0"]))
    assert n == 0 and f == []
    # a repeated axis column (T … T [2]) is a second grid, not a property with an outlier
    n, f = _run(["T", "E", "T [2]"], _rows(AX, ["730", "710", "690", "670", "650", "630"],
                                            ["20", "100", "200", "300", "400", "500"]))
    assert f == []


def test_too_few_points_not_tested() -> None:
    n, f = _run(["T (K)", "k"], _rows(AX[:5], ["4.7", "2.2", "2.3", "2.4", "2.5"]))
    assert n == 0 and f == []


def test_exponential_growth_is_not_found() -> None:
    times = ["1.21", "3.35", "9.10", "24.9", "67.0", "183.4"]   # ×e per step
    n, f = _run(["Size", "CPU time (s)"], _rows(["2", "4", "6", "8", "10", "12"], times))
    assert n == 1 and f == []
