"""bench realtables on synthetic stand-ins for extracted tables."""
from __future__ import annotations

import random

from test_table_detectors import mk

from paperaudit.eval.realtables import _run_all, _tested, variants


def _table():  # type: ignore[no-untyped-def]
    rows = [["A", "12.31", "45.62", "78.93"], ["B", "13.04", "44.18", "80.27"],
            ["C", "11.87", "46.95", "77.36"], ["D", "12.66", "45.01", "79.12"]]
    return mk(["Method", "x", "y", "z"], rows)


def test_variants_plant_detectable_errors_and_clean_stays_clean() -> None:
    vs = variants(_table(), random.Random(0))
    kinds = [k for k, _, _ in vs]
    assert kinds == ["clean", "clean", "avg_row", "dup_row"]
    by = {(k, n[:4]): t for k, t, n in vs}
    for (k, _), t in by.items():
        found = [f.detector for f in _run_all("D", t)]
        if k == "clean":
            assert not [d for d in found if not d.startswith("provenance.baseline_tagging")]
        elif k == "avg_row":
            assert any(d.startswith("recompute.derived") for d in found)
        else:
            assert any(d.startswith("dup.table_rows") for d in found)
    avg = next(t for k, t, n in vs if n.startswith("with"))
    assert _tested("D", avg, "recompute.derived")


def test_too_small_table_and_uninformative_rows() -> None:
    assert variants(mk(["k", "a", "b", "c"], [["A", "1", "2", "3"]]), random.Random(0)) == []
    low = mk(["k", "a", "b", "c"], [[c, "0", "1", "2"] for c in "ABCD"])
    vs = variants(low, random.Random(0))
    assert ("dup_row", None, "no informative row") in vs
