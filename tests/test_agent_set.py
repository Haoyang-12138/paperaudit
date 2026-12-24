"""AGT-06: every paper in a set gets tier 1 (baseline + screen); escalation picks deep passes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.fingerprint.corpus import run_set

SHARED = ("Proposed", ["-31.427", "-44.183", "-52.906"])


def _rows(k: int) -> list[tuple[str, list[str]]]:
    return [("Baseline", [f"-1{k}.11{k}", f"-1{k}.40{k}", f"-1{k}.99{k}"])]


@pytest.fixture(scope="module")
def pdfs(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    d = tmp_path_factory.mktemp("set")
    out = []
    specs = [("seed", "alloy 5083", _rows(1) + [SHARED]),
             ("reuse", "steel 316L", _rows(2) + [SHARED]),     # same row, other material
             ("other", "titanium Ti64", _rows(3) + [("Proposed", ["-7.513", "-8.624", "-9.735"])])]
    for i, (name, mat, rows) in enumerate(specs):
        p = d / f"{name}.pdf"
        _write_pdf(p, _paper(f"Synthetic study {name}", f"10.5555/s{i}", mat, rows, FILLER_REFS))
        out.append(p)
    return out


def _screen(calls: list[str]) -> Any:
    reported: set[str] = set()

    def step(system: str, user: str, schema: dict) -> dict:
        assert "Cross-paper matches involving this paper" in user   # context reaches the agent
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        calls.append(paper)
        if paper == "other" and paper not in reported:
            reported.add(paper)
            return {"action": "report", "issues": [{
                "paper": "other", "title": "Method text", "claim": "Check the method section.",
                "quotes": [{"paper": "other", "page": 1, "text": "Synthetic study other"}]}]}
        return {"action": "done"}
    return step


def test_hosted_mode_plans_every_paper_without_screening(pdfs: list[Path], tmp_path: Path) -> None:
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    st = {d["paper"]: d for d in s["plan"]}
    assert set(st) == {"seed", "reuse", "other"}
    assert st["seed"]["status"] == "deep" and "seed" in st["seed"]["reasons"]
    assert st["reuse"]["status"] == "deep"                         # cross-paper candidate
    assert st["other"]["status"] == "not_screened"                 # never "clean"
    assert s["fingerprint_only"] == []                             # baseline ran on every paper
    todo = (tmp_path / "set" / "agent" / "AGENT_TODO.md").read_text()
    assert "- other" in todo and "### reuse" in todo
    md = Path(s["report"]).read_text()
    assert "Investigation plan" in md and "(pending)" in md and "| other | not screened |" in md


def test_api_mode_screens_all_and_deepens_only_escalated(pdfs: list[Path], tmp_path: Path) -> None:
    screened: list[str] = []
    deep_calls: list[str] = []

    def deep(system: str, user: str, schema: dict) -> dict:
        deep_calls.append(user)
        return {"action": "done"}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], budget=2,
                screen_step=_screen(screened), deep_step=deep)
    st = {d["paper"]: d["status"] for d in s["plan"]}
    inv = tmp_path / "set" / "agent"
    assert sorted(json.loads((inv / "screened.json").read_text())) == ["other", "reuse", "seed"]
    assert st["seed"] == "deep" and st["reuse"] == "deep"
    # budget 2: the screen-only paper is ranked below and reported as such, not dropped
    assert st["other"] in {"not_investigated_budget", "screen_found_nothing"}
    assert len(deep_calls) == 2
    md = Path(s["report"]).read_text()
    assert "| seed | investigated in depth |" in md and "(pending)" not in md
    assert "Agent screen findings (1" in md                        # the verified screen issue
    # rerun is incremental: nothing screened or deepened twice
    n_screen, n_deep = len(screened), len(deep_calls)
    run_set(pdfs, tmp_path / "set", seed=pdfs[0], budget=2,
            screen_step=_screen(screened), deep_step=deep)
    assert (len(screened), len(deep_calls)) == (n_screen, n_deep)
