"""recompute.confusion: synthetic known-positive and known-negative fixtures."""
from __future__ import annotations

from test_table_detectors import ctx, mk

from paperaudit.detectors import execute
from paperaudit.detectors.t0.confusion import RecomputeConfusion

CAP = "Table 3. Confusion matrix of the test set."
COLS = ["True", "Cat", "Dog", "Bird", "Recall (%)"]
# recall: Cat 40/50 = 80.0, Dog 45/50 = 90.0, Bird 27/30 = 90.0; accuracy 112/130 = 86.2 %
ROWS = [["Cat", "40", "8", "2", "80.0"], ["Dog", "4", "45", "1", "90.0"],
        ["Bird", "1", "2", "27", "90.0"]]


def _run(rows: list[list[str]], caption: str = CAP, cols: list[str] = COLS
         ) -> tuple[int, list[str]]:
    t = mk(cols, rows)
    t.caption = caption
    r = execute(RecomputeConfusion(), ctx(t))
    return r.n_tested, [f.observed for f in r.findings]


def test_consistent_matrix_passes() -> None:
    assert _run(ROWS, CAP + " Overall accuracy 86.2 %.") == (4, [])


def test_wrong_recall_and_accuracy_found() -> None:
    rows = [r[:] for r in ROWS]
    rows[1][4] = "93.0"
    n, f = _run(rows, CAP + " Overall accuracy 91.5 %.")
    assert n == 4 and len(f) == 2
    assert any("'Dog'" in x and "93.0" in x for x in f) and any("91.5" in x for x in f)


def test_true_classes_in_columns_accepted() -> None:
    # the same scores read column-wise: precision row under each class column
    rows = [["Cat", "40", "4", "1"], ["Dog", "8", "45", "2"], ["Bird", "2", "1", "27"],
            ["Recall", "80.0", "90.0", "90.0"]]
    assert _run(rows, cols=["Pred", "Cat", "Dog", "Bird"]) == (3, [])


def test_normalised_or_unlabelled_not_tested() -> None:
    norm = [["Cat", "80", "16", "4", "80"], ["Dog", "8", "90", "2", "90"],
            ["Bird", "3", "7", "90", "90"]]
    assert _run(norm) == (0, [])                          # rows sum to 100: no counts
    assert _run(ROWS, "Table 3. Results per class.") == (0, [])
