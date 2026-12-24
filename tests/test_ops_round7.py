"""LLM usage/cost records, audit events for downgrades, ledger schema version."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from paperaudit.llm import CachedProvider, record_usage, usage_summary


class _P:
    name, model = "anthropic", "model-x"

    def __init__(self) -> None:
        self.last_usage: dict[str, Any] | None = None

    def complete_json(self, system: str, user: str, schema: dict, images: Any = None) -> dict:
        self.last_usage = {"input_tokens": 1200, "output_tokens": 300}
        return {"ok": True}


def test_usage_is_recorded_and_priced_only_when_configured(tmp_path: Path) -> None:
    prov = CachedProvider(_P(), tmp_path / "llm_cache")
    prov.complete_json("s", "u", {})
    prov.complete_json("s", "u", {})            # cache hit
    s = usage_summary(tmp_path / "llm_usage.jsonl")["model-x"]
    assert (s["calls"], s["cached"], s["input_tokens"], s["output_tokens"]) == (2, 1, 1200, 300)
    assert s["cost"] is None                     # no prices shipped
    prices = tmp_path / "prices.yaml"
    prices.write_text("model-x: {input: 2.0, output: 10.0}\n")   # user-supplied, synthetic
    log = tmp_path / "priced.jsonl"
    record_usage(log, _P(), {"input_tokens": 1_000_000, "output_tokens": 100_000}, False,
                 env={"PAPERAUDIT_PRICES": str(prices)})
    assert usage_summary(log)["model-x"]["cost"] == pytest.approx(3.0)


def test_agent_rejections_and_caps_are_audit_events(tmp_path: Path) -> None:
    from paperaudit.agent.orchestrate import log_outcome_events

    kept = [{"finding_id": "F1", "severity": "minor",
             "extra": {"agent_proposed_severity": "critical"}}]
    log_outcome_events(tmp_path, "p", [{"issue": {"title": "made up"},
                                        "reasons": ["quote not found in p"]}], kept)
    ev = [json.loads(x) for x in (tmp_path / "logs" / "audit_event.jsonl").read_text()
          .splitlines()]
    assert [e["kind"] for e in ev] == ["issue_rejected", "severity_capped"]
    assert "quote not found" in ev[0]["detail"] and ev[1]["finding_id"] == "F1"
    assert "proposed critical, capped to minor" in ev[1]["detail"]


def test_ledger_schema_version(tmp_path: Path) -> None:
    from paperaudit.ledger import SCHEMA_VERSION, LedgerVersionError, open_ledger

    db = tmp_path / "l.sqlite"
    open_ledger(db).close()
    assert sqlite3.connect(db).execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    open_ledger(db).close()                      # reopening is fine
    c = sqlite3.connect(db)
    c.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    c.commit()
    c.close()
    with pytest.raises(LedgerVersionError):
        open_ledger(db)
