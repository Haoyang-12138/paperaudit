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


def test_difference_column_is_benign() -> None:
    mem = ["1024.5", "1310.2", "1622.8", "2048.1", "2602.7", "3111.4", "3890.6"]
    delta = [f"{float(m) - 1024.5:.1f}" for m in mem]
    for head in ("∆ Mem (MiB)", "Overhead (MiB)"):
        r = _run(["Model", "Memory (MiB)", head], [f"m{i}" for i in range(7)], mem, delta)
        assert r.findings and all(f.status.value == "explained_benign" for f in r.findings)
    # no telling header, but slope 1: value = axis − constant
    r = _run(["Model", "Memory (MiB)", "Extra"], [f"m{i}" for i in range(7)], mem, delta)
    assert r.findings and all(f.status.value == "explained_benign" for f in r.findings)


def test_descriptive_statistics_mean_column_is_not_a_row_summary() -> None:
    from paperaudit.detectors.t0.derived import RecomputeDerived

    rows = [["SP", "46.6", "91.5", "61.53", "12.53"], ["NMS", "9.5", "26.5", "17.01", "4.45"],
            ["AAR", "3.6", "6.4", "4.81", "0.66"]]
    r = execute(RecomputeDerived(), ctx(mk(["Feature", "Min", "Max", "Mean", "SD"], rows)))
    assert r.findings == []
    # an ordinary per-row mean of trial columns is still checked
    rows2 = [["A", "1.0", "2.0", "3.0", "2.5"], ["B", "2.0", "2.0", "2.0", "2.0"]]
    r2 = execute(RecomputeDerived(), ctx(mk(["M", "Run 1", "Run 2", "Run 3", "Mean"], rows2)))
    assert len(r2.findings) == 1


def test_polar_grid_control_by_re_pairing() -> None:
    import math

    from paperaudit.detectors.t0.patterns import _shuffled_control, polar_grid

    pts = [(100 + r * math.cos(math.radians(45 * k + 10)), 50 + r * math.sin(math.radians(45 * k + 10)))
           for r in (8.0, 18.0) for k in range(8)]
    pts = [(round(x, 4), round(y, 4)) for x, y in pts]
    assert polar_grid(pts, 1e-4)
    assert _shuffled_control(pts, 1e-4) == 0   # the geometry, not the format, makes the grid


def test_alternation_permutation_test() -> None:
    from decimal import Decimal

    from paperaudit.detectors.t0.patterns import alternation_p

    alt = [Decimal(v) for v in ("10.12", "10.31", "10.09", "10.33", "10.11", "10.29", "10.08",
                                "10.34", "10.13", "10.30", "10.10", "10.32", "10.07", "10.35",
                                "10.14", "10.28")]
    p = alternation_p(alt, sims=4000)
    assert p is not None and p < 0.001
    import random

    rng = random.Random(3)
    noise = [Decimal(f"{10.2 + rng.gauss(0, 0.1):.2f}") for _ in range(12)]
    q = alternation_p(noise, sims=4000)
    assert q is not None and q > 0.01


def test_rows_equal_where_both_print_numbers() -> None:
    from paperaudit.detectors.t0.dup_rows import DupTableRows

    rows = [["0Zn RD", "166.0", "236.2", "14.2", "3.2"], ["0Zn 45", "159.4", "273.0", "14.5", ""],
            ["1.2Zn RD", "159.4", "273.0", "14.5", "6.6"], ["1.2Zn 45", "165.3", "242.0", "21.3", ""]]
    r = execute(DupTableRows(), ctx(mk(["Alloy", "TYS", "UTS", "UE", "IE"], rows)))
    obs = [f.observed for f in r.findings]
    assert any("'0Zn 45' and '1.2Zn RD' are identical in all 3 columns" in o for o in obs)
    assert not any("'0Zn RD'" in o for o in obs)
