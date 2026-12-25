"""dup.table_rows: repeated blocks of consecutive rows, reported once (DET-06)."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.dup_rows import DupTableRows
from paperaudit.models import Severity, Status

BLOCK = [["12.34", "5.678"], ["23.45", "6.789"], ["34.56", "7.891"]]


def _rows(labels: list[str], block: list[list[str]]) -> list[list[str]]:
    return [[lab, *vals] for lab, vals in zip(labels, block, strict=True)]


def test_block_of_short_rows_across_tables_is_found() -> None:
    # each row has only two cells (too short on its own), the three-row block is not
    t1 = mk(["Sample", "a", "b"], _rows(["S1", "S2", "S3"], BLOCK) + [["S4", "1.111", "2.222"]],
            caption="Table 1. Alloy A at 300 K.")
    t2 = mk(["Sample", "a", "b"], [["T0", "9.876", "5.432"]] + _rows(["T1", "T2", "T3"], BLOCK),
            tid="Table 2", caption="Table 2. Alloy B at 500 K.")
    run = execute(DupTableRows(), ctx(t1, t2))
    blocks = [f for f in run.findings if "consecutive rows" in f.observed]
    assert len(blocks) == 1
    assert blocks[0].severity == Severity.major and blocks[0].extra["rows"] == 3


def test_row_pairs_inside_a_block_are_merged() -> None:
    long_block = [[*b, f"{i}9.123"] for i, b in enumerate(BLOCK, 1)]
    t1 = mk(["Sample", "a", "b", "c"], _rows(["S1", "S2", "S3"], long_block))
    t2 = mk(["Sample", "a", "b", "c"], _rows(["T1", "T2", "T3"], long_block), tid="Table 2")
    run = execute(DupTableRows(), ctx(t1, t2))
    row_pairs = [f for f in run.findings if "have identical values" in f.observed]
    blocks = [f for f in run.findings if "consecutive rows" in f.observed]
    assert len(blocks) == 1 and row_pairs == []


def test_same_labels_same_conditions_is_benign() -> None:
    t1 = mk(["Sample", "a", "b"], _rows(["S1", "S2", "S3"], BLOCK), caption="Table 1. Main.")
    t2 = mk(["Sample", "a", "b"], _rows(["S1", "S2", "S3"], BLOCK), tid="Table 2",
            caption="Table 2. Main.")
    blocks = [f for f in execute(DupTableRows(), ctx(t1, t2)).findings
              if "consecutive rows" in f.observed]
    assert len(blocks) == 1 and blocks[0].status == Status.explained_benign


def test_two_rows_or_trivial_blocks_are_not_found() -> None:
    t1 = mk(["Sample", "a", "b"], _rows(["S1", "S2"], BLOCK[:2]) + [["S3", "1.111", "2.222"]])
    t2 = mk(["Sample", "a", "b"], _rows(["T1", "T2"], BLOCK[:2]) + [["T3", "3.333", "4.444"]],
            tid="Table 2")
    assert not [f for f in execute(DupTableRows(), ctx(t1, t2)).findings
                if "consecutive rows" in f.observed]
    triv = [["0", "1"], ["1", "0"], ["0", "0"]]
    t3 = mk(["S", "a", "b"], _rows(["a", "b", "c"], triv))
    t4 = mk(["S", "a", "b"], _rows(["d", "e", "f"], triv), tid="Table 2")
    assert not [f for f in execute(DupTableRows(), ctx(t3, t4)).findings
                if "consecutive rows" in f.observed]


def test_overlapping_run_in_one_table_is_not_a_copy() -> None:
    # a constant table (every row equal) must not pair a run with itself shifted by one
    same = [["12.34", "5.678"]] * 4
    t = mk(["S", "a", "b"], _rows(["a", "b", "c", "d"], same))
    blocks = [f for f in execute(DupTableRows(), ctx(t)).findings
              if "consecutive rows" in f.observed]
    assert blocks == []
