"""recompute.rank_percent: synthetic known-positive and known-negative fixtures."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.rank_percent import RankPercent


def _run(cols: list[str], rows: list[list[str]]) -> tuple[int, list[str]]:
    r = execute(RankPercent(), ctx(mk(cols, rows)))
    return r.n_tested, [f.observed for f in r.findings]


RANK_COLS = ["Method", "Accuracy (%)", "Rank"]


def test_consistent_ranks_with_ties_pass() -> None:
    rows = [["A", "91.2", "1"], ["B", "88.0", "2.5"], ["C", "88.0", "2.5"], ["D", "80.1", "4"]]
    assert _run(RANK_COLS, rows) == (1, [])
    rows_min = [["A", "91.2", "1"], ["B", "88.0", "2"], ["C", "88.0", "2"], ["D", "80.1", "4"]]
    assert _run(RANK_COLS, rows_min) == (1, [])


def test_rank_out_of_order_found() -> None:
    rows = [["A", "91.2", "1"], ["B", "88.0", "2"], ["C", "85.5", "4"], ["D", "80.1", "3"],
            ["E", "79.0", "5"], ["F", "70.0", "6"]]
    n, f = _run(RANK_COLS, rows)
    assert n == 1 and len(f) == 2 and any("'C'" in x for x in f) and any("'D'" in x for x in f)


def test_percent_of_total() -> None:
    cols = ["Phase", "Count", "Share (%)"]
    ok = [["a", "50", "25.0"], ["b", "30", "15.0"], ["c", "120", "60.0"], ["Total", "200", "100.0"]]
    assert _run(cols, ok) == (1, [])
    bad = [["a", "50", "25.0"], ["b", "30", "15.0"], ["c", "60", "40.0"], ["d", "60", "30.0"]]
    n, f = _run(cols, bad)
    assert n == 1 and len(f) == 1 and "'c'" in f[0]


def test_no_rule_found_is_not_tested() -> None:
    rows = [["A", "91.2", "3"], ["B", "88.0", "1"], ["C", "85.5", "4"], ["D", "80.1", "2"]]
    assert _run(RANK_COLS, rows) == (0, [])
    assert _run(["Method", "Accuracy (%)", "Recall (%)"],
                [["A", "91.2", "80.0"], ["B", "88.0", "70.0"], ["C", "85.5", "60.0"]]) == (0, [])


def test_percent_unit_is_not_a_share() -> None:
    from paperaudit.detectors.t0.rank_percent import PERCENT

    assert not PERCENT.search("Accuracy (%)") and PERCENT.search("Share (%)")
    assert PERCENT.search("%") and PERCENT.search("Percentage") and PERCENT.search("% of total")
