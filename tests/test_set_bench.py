"""The synthetic paper-set benchmark runs end to end and gets every reuse class right."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")
pytest.importorskip("matplotlib")

from paperaudit.eval.set_inject import TYPES, run


def test_set_bench_all_types(tmp_path: Path) -> None:
    r = run(tmp_path, n_per_type=1, seed=3)
    for kind in TYPES:
        assert r.found[kind] == r.total[kind] == 1, (kind, r.details)
        assert r.right_class[kind] == 1, (kind, r.details)
