"""Model budget (ORC-01): PAPERAUDIT_MAX_TOKENS / PAPERAUDIT_MAX_COST stop further calls."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from paperaudit.llm import BudgetExceeded, CachedProvider, check_budget


def _log(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")


def row(inp: int, out: int, cost: float | None, cached: bool = False) -> dict:
    return {"at": "x", "provider": "p", "model": "m", "cached": cached,
            "input_tokens": inp, "output_tokens": out, "cost": cost}


def test_budgets(tmp_path: Path) -> None:
    log = tmp_path / "llm_usage.jsonl"
    _log(log, [row(600, 300, 0.02), row(50, 50, None, cached=True)])
    check_budget(log, {})                                         # no budget set
    check_budget(log, {"PAPERAUDIT_MAX_TOKENS": "1000"})          # 900 < 1000
    with pytest.raises(BudgetExceeded):
        check_budget(log, {"PAPERAUDIT_MAX_TOKENS": "900"})
    with pytest.raises(BudgetExceeded):
        check_budget(log, {"PAPERAUDIT_MAX_COST": "0.01"})
    check_budget(log, {"PAPERAUDIT_MAX_COST": "0.05"})


class Fake:
    name, model = "fake", "m"

    def __init__(self) -> None:
        self.calls = 0
        self.last_usage = {"input_tokens": 700, "output_tokens": 400}

    def complete_json(self, system, user, schema, images=None):
        self.calls += 1
        return {"ok": self.calls}


def test_cached_answers_are_still_served_after_the_budget(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PAPERAUDIT_MAX_TOKENS", "1000")
    inner = Fake()
    p = CachedProvider(inner, tmp_path / "cache")
    assert p.complete_json("s", "u1", {}) == {"ok": 1}             # 1100 tokens now spent
    assert p.complete_json("s", "u1", {}) == {"ok": 1}             # cached: allowed
    with pytest.raises(BudgetExceeded):
        p.complete_json("s", "u2", {})
    assert inner.calls == 1
