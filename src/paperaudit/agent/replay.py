"""Replay an investigation (AGT-03): each kept agent issue with the evidence behind it.

The log written by :class:`~paperaudit.agent.tools.Toolbox` holds every call with its full
result; an issue's evidence names result ids, so a reader can see exactly which call produced
which number. A cited id that is not in the log is counted and shown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _results(inv: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    path = inv / "agent_results.jsonl"
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if "result_id" in r:          # delivery records have no result of their own
                    out[r["result_id"]] = r
    return out


def replay(inv: Path, finding_id: str | None = None, width: int = 600) -> tuple[str, int]:
    results = _results(inv)
    L: list[str] = []
    missing = 0
    for kind in ("screen", "deep"):
        path = inv / f"agent_findings_{kind}.json"
        if not path.exists():
            continue
        for f in json.loads(path.read_text("utf-8")):
            if finding_id and f["finding_id"] != finding_id:
                continue
            ex = f.get("extra") or {}
            head = (f"## {f['finding_id']} ({kind}) [{f['severity']}; agent proposed "
                    f"{ex.get('agent_proposed_severity')}, cap {ex.get('severity_cap')}]")
            L += [head, f["observed"], ""]
            for a in f.get("anchors", []):
                if a.get("verbatim"):
                    L.append(f"- quote p.{a.get('page')}: “{a['verbatim'][:300]}”")
            for e in ex.get("evidence", []):
                rid = e.get("result_id")
                if not rid:
                    continue
                r = results.get(rid)
                if r is None:
                    missing += 1
                    L.append(f"- {rid}: MISSING from agent_results.jsonl")
                    continue
                res = json.dumps(r["result"], default=str, ensure_ascii=False)
                L.append(f"- {rid} {r['tool']}({json.dumps(r['args'], ensure_ascii=False)}) → "
                         f"{res[:width]}{' …' if len(res) > width else ''}")
            for n in ex.get("verification_notes", []):
                L.append(f"  note: {n}")
            r_ = f.get("refuter") or {}
            if r_.get("model"):
                verdict = ("contested — " + r_.get("notes", "") if r_.get("contested")
                           else "no benign explanation found")
                L.append(f"- refuter ({r_['model']}): {verdict}")
            L.append("")
    if not L:
        L = ["No kept agent issues" + (f" with id {finding_id}" if finding_id else "") + "."]
    return "\n".join(L), missing
