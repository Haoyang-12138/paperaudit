"""What an agent actually read, measured from the tool log, not from what it says (AGT-04).

A screen that opened two pages of a twelve-page paper did not "find nothing" in the paper;
it found nothing in two pages. Coverage counts pages read as text or rendered as images and
tables opened, per paper, from ``agent_results.jsonl``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MIN_PAGE_FRACTION = 0.5   # a screen must read at least half the pages to count as complete


def coverage(inv: Path, tb: Any, passes: tuple[str, ...] = ("screen", "deep", "")
             ) -> dict[str, dict[str, Any]]:
    seen: dict[str, dict[str, set[Any]]] = {n: {"pages": set(), "tables": set(), "partial": set()}
                                           for n in tb.papers}
    path = inv / "agent_results.jsonl"
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            a, res = r.get("args") or {}, r.get("result") or {}
            paper = a.get("paper")
            if paper not in seen or r.get("pass", "") not in passes or "error" in res:
                continue
            if r["tool"] == "read_page" and res.get("next_offset") is None:
                seen[paper]["pages"].add(int(a.get("page", 0)))      # read to the end
            elif r["tool"] == "read_page":
                seen[paper]["partial"].add(int(a.get("page", 0)))
            elif r["tool"] == "render_page" and res.get("vision") is not False:
                seen[paper]["pages"].add(int(a.get("page", 0)))
            elif r["tool"] == "get_table":
                seen[paper]["tables"].add(a.get("table"))
    out = {}
    for n, s in seen.items():
        info = tb.t_paper_info(n)
        n_pages, tables = info["pages"], info["tables"]
        pages = sorted(p for p in s["pages"] if 1 <= p <= n_pages)
        out[n] = {"pages_read": pages, "n_pages": n_pages,
                  "pages_partly_read": sorted(set(s["partial"]) - set(pages)),
                  "tables_opened": sorted(t for t in s["tables"] if t in tables),
                  "n_tables": len(tables),
                  "complete": n_pages > 0 and len(pages) >= MIN_PAGE_FRACTION * n_pages}
    return out


def describe(c: dict[str, Any]) -> str:
    t = f", {len(c['tables_opened'])}/{c['n_tables']} tables" if c["n_tables"] else ""
    return f"{len(c['pages_read'])}/{c['n_pages']} pages{t}"
