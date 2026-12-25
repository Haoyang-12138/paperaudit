"""recompute.f1_dice: synthetic known-positive and known-negative fixtures."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.f1 import RecomputeF1Dice


def _run(cols: list[str], rows: list[list[str]], caption: str = "Table 1. Results."
         ) -> tuple[int, list[str]]:
    t = mk(cols, rows)
    t.caption = caption
    r = execute(RecomputeF1Dice(), ctx(t))
    return r.n_tested, [f.observed for f in r.findings]


COLS = ["Method", "Precision", "Recall", "F1"]


def test_consistent_f1_passes_fraction_and_percent() -> None:
    assert _run(COLS, [["A", "0.80", "0.60", "0.69"], ["B", "0.90", "0.90", "0.90"]]) == (2, [])
    assert _run(COLS, [["A", "80.0", "60.0", "68.6"]]) == (1, [])


def test_f1_off_is_found() -> None:
    n, f = _run(COLS, [["A", "0.80", "0.60", "0.69"], ["B", "0.70", "0.65", "0.74"]])
    assert n == 2 and len(f) == 1 and "'B'" in f[0] and "2·P·R/(P+R)" in f[0]


def test_averaged_scores_skipped() -> None:
    rows = [["A", "0.80", "0.60", "0.74"], ["Average", "0.70", "0.65", "0.80"]]
    assert _run(COLS, rows, "Table 1. Macro-averaged scores.") == (0, [])
    assert _run(COLS, [["Mean", "0.70", "0.65", "0.80"]]) == (0, [])


def test_metrics_as_rows_and_dice() -> None:
    rows = [["Precision", "0.80", "0.70"], ["Recall", "0.60", "0.65"], ["F1", "0.69", "0.80"]]
    n, f = _run(["Metric", "Ours", "Base"], rows)
    assert n == 2 and len(f) == 1 and "'Base'" in f[0]
    dice = [["liver", "75.0", "85.7"], ["kidney", "60.0", "80.0"]]
    n, f = _run(["Organ", "IoU (%)", "Dice (%)"], dice)
    assert n == 2 and len(f) == 1 and "'kidney'" in f[0]   # 2·60/160 = 75.0
