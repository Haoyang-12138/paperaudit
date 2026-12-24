"""Which papers get a deep investigation (AGT-05). Deterministic; the agent cannot change it.

A paper is escalated when any of these holds:

* ``baseline_core``  — a baseline detector reported a minor-or-worse candidate on a main result;
* ``baseline_open``  — a major-or-worse candidate whose bearing on the main results is unknown
  (no claim card): it cannot be ruled out, so it counts, with a lower weight;
* ``cross_paper``    — a cross-paper match on it is a P-candidate or P-strong;
* ``screen``         — the agent screen reported at least one verified, anchored suspicion;
* ``seed`` / ``related`` — it is the seed paper, or shares the seed's first author, device,
  sample or data set.

The screen can only add papers. Over budget, papers are ranked by priority; the rest are
reported as "not investigated (budget)". Papers that were screened without flags are reported
as "screen found nothing", never as clean.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERE = {"minor", "major", "critical"}
P_CLASSES = {"P-candidate", "P-strong"}
WEAK_CLASSES = {"reporting_issue", "undetermined"}
WEIGHT = {"seed": 100, "cross_paper": 40, "baseline_core": 30, "related": 20,
          "cross_paper_weak": 15, "baseline_open": 12, "screen": 10}


@dataclass
class PaperFacts:
    name: str
    baseline: list[dict[str, Any]] = field(default_factory=list)    # findings.json entries
    cross: list[dict[str, Any]] = field(default_factory=list)       # cross-paper findings on it
    screen: list[dict[str, Any]] = field(default_factory=list)      # verified screen findings
    seed: bool = False
    related: list[str] = field(default_factory=list)                # e.g. "same first author"
    screened: bool = False


@dataclass
class Decision:
    paper: str
    status: str                  # deep | not_investigated_budget | screen_found_nothing |
    reasons: list[str]           # not_screened
    priority: int = 0


def reasons_for(p: PaperFacts) -> list[str]:
    r = []
    if p.seed:
        r.append("seed")
    if any(f.get("status") == "candidate" and f.get("severity") in SEVERE
           and (f.get("extra") or {}).get("core") for f in p.baseline):
        r.append("baseline_core")
    elif any(f.get("status") == "candidate" and f.get("severity") in ("major", "critical")
             and (f.get("extra") or {}).get("core") is None for f in p.baseline):
        r.append("baseline_open")
    classes = {(f.get("extra") or {}).get("reuse_class") or "undetermined" for f in p.cross}
    if classes & P_CLASSES:
        r.append("cross_paper")
    elif classes & WEAK_CLASSES:
        r.append("cross_paper_weak")   # unexplained shared data without a core/identity signal
    if p.screen:
        r.append("screen")
    if p.related:
        r.append("related")
    return r


def plan(papers: list[PaperFacts], budget: int) -> list[Decision]:
    out = []
    for p in papers:
        r = reasons_for(p)
        if r:
            out.append(Decision(p.name, "deep", r, sum(WEIGHT[x] for x in r)))
        elif p.screened and any(f.get("status") == "candidate" and f.get("severity") in SEVERE
                                for f in p.baseline):
            out.append(Decision(p.name, "screen_nothing_baseline_open", []))
        elif p.screened:
            out.append(Decision(p.name, "screen_found_nothing", []))
        else:
            out.append(Decision(p.name, "not_screened", []))
    deep = sorted((d for d in out if d.status == "deep"), key=lambda d: (-d.priority, d.paper))
    for d in deep[budget:]:
        d.status = "not_investigated_budget"
    return out


LABEL = {"deep": "investigated in depth",
         "not_investigated_budget": "not investigated (budget)",
         "screen_found_nothing": "screen found nothing (not the same as clean)",
         "not_screened": "not screened",
         "screen_incomplete": "screen stopped early (step budget or model errors; "
                              "incomplete, not clean; resumes on the next run)",
         "screen_partial": "screen did not read every page (partial, not clean; resumes on "
                          "the next run)",
         "screen_nothing_baseline_open": "screen added nothing; baseline issues remain open "
                                         "(not on a main result)"}
