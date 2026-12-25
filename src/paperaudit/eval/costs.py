"""Detector cost and yield (EVA-05): from audit logs and reviewer decisions, per detector —
runs, how often it could not run, time, candidates, and what reviewers decided about them.
Used to move detectors between T0/T1/T2."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def expand(paths: list[Path]) -> list[Path]:
    """A run directory, or a folder holding many runs (any depth): every directory with a
    ``logs/audit_run.jsonl`` or a ``findings.json``."""
    out: list[Path] = []
    for p in paths:
        if (p / "logs" / "audit_run.jsonl").exists() or (p / "findings.json").exists():
            out.append(p)
            continue
        found = {q.parent.parent for q in p.rglob("logs/audit_run.jsonl")}
        found |= {q.parent for q in p.rglob("findings.json")}
        out.extend(sorted(found))
    return list(dict.fromkeys(out))


MIN_RUNS = 5        # below this, say nothing about a detector
MIN_REVIEWS = 3
NOISY_FP = 0.5      # share of reviewed candidates called false positive
SLOW_S = 5.0        # seconds per run


def advice(stats: dict[str, dict[str, Any]]) -> list[str]:
    """Plain-text hints for moving detectors between tiers. Fixed thresholds, no model."""
    out = []
    for det, s in sorted(stats.items()):
        runs = s.get("runs", 0) or 0
        conf, fp = s.get("review_confirmed", 0), s.get("review_false_positive", 0)
        if runs >= MIN_RUNS and s.get("not_run", 0) == runs:
            why: dict[str, int] = s.get("why") or {}
            top = max(why, key=lambda k: why[k])[:120] if why else "no reason logged"
            out.append(f"{det}: never ran in {runs:.0f} runs — prerequisites never met "
                       f"({top}); check what it needs before relying on its silence")
        elif runs >= MIN_RUNS and s.get("tested", 0) == 0 and s.get("candidates", 0) == 0:
            out.append(f"{det}: ran {runs:.0f} times but tested 0 records")
        if conf + fp >= MIN_REVIEWS and fp / (conf + fp) >= NOISY_FP:
            out.append(f"{det}: {fp:.0f} of {conf + fp:.0f} reviewed candidates were false "
                       "positives — tighten it or lower its default severity")
        if runs >= MIN_RUNS and s.get("seconds", 0) / runs >= SLOW_S:
            out.append(f"{det}: {s['seconds'] / runs:.1f} s per run — candidate for a later "
                       "tier or for running only on escalated papers")
    return out


def collect(run_dirs: list[Path]) -> dict[str, dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = defaultdict(lambda: defaultdict(float))
    for d in run_dirs:
        log = d / "logs" / "audit_run.jsonl"
        if log.exists():
            for line in log.read_text("utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                det = r.get("detector") or r.get("detector_id")
                if not det:
                    continue
                s = stats[det]
                s["runs"] += 1
                s["not_run"] += r.get("result") == "not_run"
                s["seconds"] += float(r.get("duration_ms") or 0) / 1000
                s["tested"] += int(r.get("n_tested") or 0)
                s["candidates"] += int(r.get("n_candidates") or 0)
                if r.get("result") == "not_run" and r.get("coverage_limit"):
                    why = s.setdefault("why", {})
                    why[r["coverage_limit"]] = why.get(r["coverage_limit"], 0) + 1
        fj = d / "findings.json"
        if fj.exists():
            data = json.loads(fj.read_text("utf-8"))
            for f in data["findings"] if isinstance(data, dict) else data:
                dec = (f.get("human_review") or {}).get("decision")
                if dec:
                    det = str(f.get("detector", "")).split(":")[0]
                    stats[det][f"review_{dec}"] += 1
    return {k: dict(v) for k, v in stats.items()}


def table(stats: dict[str, dict[str, Any]]) -> str:
    L = [("| detector | runs | not run | s/run | candidates | confirmed | false pos. | "
          "confirmed rate |"), "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for det, s in sorted(stats.items()):
        runs = s.get("runs", 0) or 0
        conf = s.get("review_confirmed", 0)
        fp = s.get("review_false_positive", 0)
        rate = f"{conf / (conf + fp):.0%}" if conf + fp else "—"
        L.append(f"| {det} | {runs:.0f} | {s.get('not_run', 0):.0f} | "
                 f"{(s.get('seconds', 0) / runs) if runs else 0:.2f} | "
                 f"{s.get('candidates', 0):.0f} | {conf:.0f} | {fp:.0f} | {rate} |")
    return "\n".join(L)
