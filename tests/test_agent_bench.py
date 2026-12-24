"""bench agent: the verification battery and the routing check both meet their expectations."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")
pytest.importorskip("matplotlib")

from paperaudit.eval.agent_bench import ROUTE, routing, verification


def test_verification_battery(tmp_path: Path) -> None:
    cases = verification(tmp_path)
    bad = [(c.name, c.expect, c.got) for c in cases if not c.ok]
    assert not bad
    assert sum(c.expect == "rejected" for c in cases) >= 8      # known negatives
    assert sum(c.expect.startswith("kept") for c in cases) >= 4  # known positives


def test_routing_one_set_per_kind(tmp_path: Path) -> None:
    res = routing(tmp_path, n_per_type=1)
    assert {k for k, _, _ in res} == set(ROUTE)
    assert [(k, e, g) for k, e, g in res if e != g] == []
