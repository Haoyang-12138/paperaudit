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


# ── pattern.grid: direction vectors as rows, scaled ─────────────────────────────────────

def _vec_rows(thetas: list[float], scale: float = 1000.0) -> list[list[str]]:
    import math
    ls, ms, ns = [], [], []
    for i, th in enumerate(thetas):
        phi = math.radians(10 + 37 * i)
        t = math.radians(th)
        ls.append(f"{scale * math.sin(t) * math.cos(phi):.6f}")
        ms.append(f"{scale * math.sin(t) * math.sin(phi):.6f}")
        ns.append(f"{scale * math.cos(t):.6f}")
    rows = [["θ", *[f"{th:.1f}" for th in thetas]], ["l 1", *ls], ["m 1", *ms], ["n 1", *ns]]
    return rows + [[f"pad{i}", *["1.0"] * len(thetas)] for i in range(5)]


def test_transposed_scaled_vectors_on_grid_are_found() -> None:
    from paperaudit.detectors import execute
    from paperaudit.detectors.t0.patterns import PatternGrid

    thetas = [0.1, 0.2, 0.4, 0.6, 0.8, 1.0, 0.3, 0.5, 0.7]
    cols = ["Param", *[f"c{i}" for i in range(len(thetas))]]
    r = execute(PatternGrid(), ctx(mk(cols, _vec_rows(thetas))))
    assert any("0.001° grid" in f.observed for f in r.findings)


def test_transposed_vectors_off_grid_are_not_found() -> None:
    from paperaudit.detectors import execute
    from paperaudit.detectors.t0.patterns import PatternGrid

    thetas = [0.1037, 0.2214, 0.4129, 0.6081, 0.8173, 1.0042, 0.3311, 0.5298, 0.7007]
    cols = ["Param", *[f"c{i}" for i in range(len(thetas))]]
    r = execute(PatternGrid(), ctx(mk(cols, _vec_rows(thetas))))
    assert r.n_tested >= 1 and not any("0.001° grid" in f.observed for f in r.findings)


def test_thin_space_digit_groups_join() -> None:
    from paperaudit.extract.pdf import Word
    from paperaudit.extract.tables import join_digit_groups

    w = [Word("999.999", 1, (100, 10, 125, 18), size=8), Word("049", 1, (126.5, 10, 136, 18), size=8),
         Word("12.5", 1, (200, 10, 215, 18), size=8), Word("731", 1, (240, 10, 250, 18), size=8)]
    out = [x.text for x in join_digit_groups(w)]
    assert out == ["999.999049", "12.5", "731"]      # a wide gap keeps separate cells apart
