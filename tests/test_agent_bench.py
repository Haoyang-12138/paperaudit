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


def test_group_level_recurring_isolated_clean(tmp_path: Path) -> None:
    from paperaudit.eval.agent_bench import group

    cases = group(tmp_path)
    assert [(c.name, c.expect, c.got) for c in cases if not c.ok] == []
    assert len(cases) == 9


def test_baseline_major_with_unknown_core_escalates() -> None:
    from paperaudit.agent.escalate import PaperFacts, plan

    major = {"status": "candidate", "severity": "major", "extra": {}}
    minor = {"status": "candidate", "severity": "minor", "extra": {}}
    off_core = {"status": "candidate", "severity": "major", "extra": {"core": False}}
    d = {x.paper: x for x in plan([PaperFacts("m", baseline=[major], screened=True),
                                   PaperFacts("n", baseline=[minor], screened=True),
                                   PaperFacts("o", baseline=[off_core], screened=True)], 5)}
    assert d["m"].status == "deep" and d["m"].reasons == ["baseline_open"]
    assert d["n"].status == d["o"].status == "screen_nothing_baseline_open"
