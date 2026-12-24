"""What an agent actually read, measured from the tool log, not from what it says (AGT-04).

A screen that opened two pages of a twelve-page paper did not "find nothing" in the paper;
it found nothing in two pages. Coverage counts pages read as text or rendered as images and
tables opened, per paper, from ``agent_results.jsonl``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# the required screening scope is every page: a page counts as read only when the delivered
# text ranges cover it contiguously from offset 0 to its end (or, for a model that sees images,
# the rendered page was delivered to it). Rendering a file the model may never open does not
# count.
MIN_PAGE_FRACTION = 1.0


def _covered(ranges: list[tuple[int, int]], total: int) -> bool:
    if total == 0:
        return bool(ranges)
    reach = 0
    for a, b in sorted(ranges):
        if a > reach:
            return False
        reach = max(reach, b)
    return reach >= total


def coverage(inv: Path, tb: Any, passes: tuple[str, ...] = ("screen", "deep", ""),
             current_only: bool = True) -> dict[str, dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {n: {"pages": set(), "ranges": {}, "totals": {},
                                          "cells": {}, "n_cells": {}} for n in tb.papers}
    path = inv / "agent_results.jsonl"
    if path.exists():
        lines = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]
        delivered = {d["delivered"] for d in lines if "delivered" in d and d.get("full")}
        for r in lines:
            if "delivered" in r:
                continue
            # an API-loop result counts only once the model answered after seeing it in full;
            # a hosted agent receives the whole result on its terminal
            if r.get("via_loop") and r["result_id"] not in delivered:
                continue
            a, res = r.get("args") or {}, r.get("result") or {}
            paper = a.get("paper")
            if paper not in seen or r.get("pass", "") not in passes or "error" in res:
                continue
            if current_only and tb.generations:
                # only reads made under the current generation of this paper count: after an
                # input, tool or prompt change the paper must be read again
                cur = {k: tb.generations.get(k, {}).get(paper) for k in ("screen", "deep")}
                gen = r.get("gen") or {}
                wanted = [k for k in ("screen", "deep") if k in passes] or ["screen", "deep"]
                if not any(gen.get(k) and gen.get(k) == cur[k] for k in wanted):
                    continue
            if r["tool"] == "read_page" and "offset" in res and "end" in res:
                pg = int(res.get("page", a.get("page", 0)))
                seen[paper]["ranges"].setdefault(pg, []).append((int(res["offset"]),
                                                                 int(res["end"])))
                seen[paper]["totals"][pg] = int(res.get("total_chars", 0))
            elif r["tool"] == "render_page" and res.get("vision") is True:
                seen[paper]["pages"].add(int(a.get("page", 0)))   # delivered to the model
            elif r["tool"] == "get_table" and "n_cells" in res:
                t = a.get("table")
                o = int(res.get("offset", 0))
                seen[paper]["cells"].setdefault(t, []).append((o, o + len(res.get("cells", []))))
                seen[paper]["n_cells"][t] = int(res["n_cells"])
    out = {}
    for n, s in seen.items():
        info = tb.t_paper_info(n)
        n_pages, tables = info["pages"], info["tables"]
        # a page with no text layer (a scan) is read only if its image reached a model that
        # sees images: an empty text read inspects nothing
        text_read = {pg for pg, rs in s["ranges"].items()
                     if s["totals"].get(pg, 0) > 0 and _covered(rs, s["totals"][pg])}
        no_text = sorted(pg for pg, tot in s["totals"].items()
                         if tot == 0 and pg not in s["pages"])
        tables_read = sorted(t for t, rs in s["cells"].items()
                             if t in tables and _covered(rs, s["n_cells"][t]))
        pages = sorted(p for p in s["pages"] | text_read if 1 <= p <= n_pages)
        partly = sorted(pg for pg in s["ranges"] if pg not in pages and 1 <= pg <= n_pages)
        out[n] = {"pages_read": pages, "n_pages": n_pages,
                  "pages_partly_read": partly,
                  "pages_without_text": no_text,
                  "tables_opened": tables_read, "n_tables": len(tables),
                  # the required scope: every page and every extracted table, in full
                  "complete": n_pages > 0 and len(pages) >= MIN_PAGE_FRACTION * n_pages
                  and len(tables_read) == len(tables)}
    return out


def describe(c: dict[str, Any]) -> str:
    t = f", {len(c['tables_opened'])}/{c['n_tables']} tables" if c["n_tables"] else ""
    return f"{len(c['pages_read'])}/{c['n_pages']} pages{t}"


def pass_complete(inv: Path, tb: Any, kind: str, paper: str) -> tuple[bool, str]:
    """The one completion gate for hosted and API passes: the pass read every page of the
    paper (delivered text ranges, or images delivered to a model that sees them). Calls a
    hosted agent made without ``--pass`` are attributed to either pass."""
    c = coverage(inv, tb, passes=(kind, ""))[paper]
    if c["complete"]:
        return True, describe(c)
    extra = (f"; pages {c['pages_without_text']} have no text layer: render them for a model "
             "that sees images" if c.get("pages_without_text") else "")
    return False, f"read {describe(c)}; every page and every table is required{extra}"
