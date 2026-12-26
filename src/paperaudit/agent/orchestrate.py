"""Two-tier investigation of a paper set (AGT-06; HANDOVER.md section 2.1).

Tier 1, every paper: the deterministic baseline (single-paper detectors, run by ``run_set``)
and an agent screen. Escalation rules (:mod:`.escalate`) then pick the papers for tier 2, a
deep agent investigation. The screen and the deep pass see the paper's baseline findings and
its cross-paper matches as context; the deep pass is not told what the screen suspected.

Modes:

* api — ``screen_step`` / ``deep_step`` drive the loops directly;
* agent-hosted — nothing is run here; ``AGENT_TODO.md`` lists the commands for Claude Code /
  Codex, and the next ``set run`` picks up what was reported
  (``agent/agent_findings_{screen,deep}.json``, ``agent/screened.json``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import Finding
from ..review.triage import refute
from .coverage import coverage, describe, pass_complete
from .escalate import LABEL, Decision, PaperFacts, plan
from .group import RELATED, GroupPaper, PaperMeta, group_section, outcomes, synthesize
from .loop import MAX_ERRORS, Step, run_loop
from .tools import PaperHandle, Toolbox


def _load(path: Path) -> Any:
    return json.loads(path.read_text("utf-8")) if path.exists() else None


def _signature(f: dict[str, Any]) -> set[str]:
    """What an agent issue rests on: verified quotes and recomputed numbers (not result ids,
    which differ between passes even for the same call)."""
    sig = {f"q:{a['doc_id']}:{' '.join((a.get('verbatim') or '').split())}"
           for a in f.get("anchors", []) if a.get("locator", "").startswith("text")
           and a.get("verbatim")}
    sig |= {f"n:{f['doc_id']}:{e.get('expr')}:{e.get('stated')}:{e.get('computed')}"
            for e in (f.get("extra") or {}).get("evidence", []) if e.get("kind") == "number"}
    return sig


def duplicates(screen: list[dict[str, Any]], deep: list[dict[str, Any]]) -> dict[str, str]:
    """Screen issues the deep pass reported again on the same evidence: screen id → deep id."""
    out = {}
    for s in screen:
        ss = _signature(s)
        for d in deep:
            if d["doc_id"] == s["doc_id"] and ss and ss & _signature(d):
                out[s["finding_id"]] = d["finding_id"]
                break
    return out


def stated_facts(tb: Toolbox, name: str) -> set[str]:
    """Identity facts a paper states: regex facts from captions and citing sentences, plus
    facts an agent recorded with a verified quote (``record_identity``: sample, instrument,
    dataset …), marked as such."""
    from .identity import load as load_identities

    out: set[str] = {f"{r['kind']}: {r['value']} (agent, quoted)"
                     for r in load_identities(tb.log_path.parent) if r["paper"] == name}
    items = tb.t_get_identity(name).get("items", {})
    for e in items.values():
        for k, vs in (e.get("caption") or {}).items():
            out |= {f"{k}: {v}" for v in vs}
        for c in e.get("citing", []):
            for k, vs in c["facts"].items():
                out |= {f"{k}: {v}" for v in vs}
    return out


def log_outcome_events(log_dir: Path, paper: str, rejected: list[dict[str, Any]],
                       kept: list[Any]) -> None:
    """ORC-02: write rejections and severity caps of agent issues to the audit log."""
    from ..auditlog import event

    for r in rejected:
        issue = r.get("issue") or {}
        event(log_dir, "issue_rejected", "; ".join(map(str, r.get("reasons", [])))
              + f" — {str(issue.get('title', ''))[:120]}", paper=paper)
    for f in kept:
        ex = f.extra if hasattr(f, "extra") else f.get("extra", {})
        sev = f.severity.value if hasattr(f, "severity") else f.get("severity")
        if ex.get("agent_proposed_severity") and ex["agent_proposed_severity"] != sev:
            event(log_dir, "severity_capped",
                  f"proposed {ex['agent_proposed_severity']}, capped to {sev} by the evidence",
                  paper=paper, finding_id=f.finding_id if hasattr(f, "finding_id")
                  else f.get("finding_id"))


def _source_hash(*mods: Any) -> str:
    import hashlib
    import inspect

    h = hashlib.sha256()
    for m in mods:
        h.update(inspect.getsource(m).encode("utf-8"))
    return h.hexdigest()[:12]


VOLATILE = {"finding_id", "created_at", "updated_at"}


def ledger_digest(path: Path) -> str:
    """A stable digest of what the tools read from a ledger (values, curves, identities) —
    the content, not the SQLite file bytes, which change without the content changing."""
    import hashlib
    import sqlite3

    if not path.exists():
        return "-"
    d = hashlib.sha256()
    with sqlite3.connect(path) as c:
        # every column the tools consume: raw and parsed values, precision, units, metric,
        # status; curve scales, points, calibration (resolution), source; identities
        queries = (
            ('SELECT id, raw, parsed, decimals, sig_figs, unit, table_id, row_key, col_key,'
             ' metric, page, status, data_nature FROM "values" ORDER BY id'),
            ("SELECT id, figure, panel, label, x_scale, y_scale, points_json, source, "
             "px_resolution_json, status FROM curves ORDER BY id"),
            ("SELECT id, sample, material, instrument, condition_json FROM identities "
             "ORDER BY id"),
        )
        for q in queries:
            for row in c.execute(q):
                d.update(json.dumps(row, default=str).encode("utf-8"))
    return d.hexdigest()


def file_digest(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "-"


def input_hash(h: PaperHandle, baseline: list[dict[str, Any]], cross: list[dict[str, Any]],
               manifest: list[str]) -> str:
    """Everything a pass on this paper reads, in full: the PDF bytes, the extracted tables,
    every baseline finding, every cross-paper match involving it, and the set it belongs to
    (document ids and library files)."""
    import hashlib

    d = hashlib.sha256()
    for part in (h.pdf, h.run_dir / "tables.json"):
        d.update(part.read_bytes() if part.exists() else b"-")
    d.update(ledger_digest(h.run_dir / "ledger.sqlite").encode("utf-8"))
    def stable(fs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        # generated ids differ between runs of the same comparison; the content does not
        return sorted(({k: v for k, v in f.items() if k not in VOLATILE} for f in fs),
                      key=lambda f: json.dumps(f, sort_keys=True, default=str))

    for obj in (stable(baseline), stable(cross), manifest):
        d.update(json.dumps(obj, sort_keys=True, default=str).encode("utf-8"))
    return d.hexdigest()


def pass_key(kind: str, inputs: str) -> str:
    """What a finished pass depends on: its prompt, the tools and their implementation, the
    evidence gate, coverage and escalation rules, and the full inputs of the paper. A change
    to any of them starts a new generation: the pass is run again and only reads made in the
    new generation count towards completing it (AGT-06)."""
    import hashlib
    from importlib import resources

    from . import coverage as cov_mod
    from . import escalate, evidence, loop, tools
    from .loop import PROMPT_VERSIONS

    cfg = resources.files("paperaudit.config")
    rules = "".join(cfg.joinpath(f).read_text("utf-8") for f in ("rules.yaml",)
                    if cfg.joinpath(f).is_file())
    parts = [PROMPT_VERSIONS[kind], _source_hash(tools, evidence, escalate, cov_mod, loop),
             hashlib.sha256(rules.encode("utf-8")).hexdigest(), inputs]
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()[:16]


def _valid(path: Path, keys: dict[str, str], stale: list[str], kind: str,
           inv: Path | None = None, tb: Any = None) -> set[str]:
    """Papers whose finished pass is still valid: same version key, and — revalidated every
    time, whoever wrote the record — the pass meets the completion gate. A list (older
    format), a different key or a pass that did not read every page is not valid."""
    from .coverage import pass_complete

    data = _load(path) or {}
    if isinstance(data, list):
        data = {n: "" for n in data}
    ok = {n for n, k in data.items() if n in keys and k == keys[n]
          and (tb is None or pass_complete(inv or path.parent, tb, kind, n)[0])}
    stale += [f"{kind}:{n}" for n in sorted(set(data) - ok) if n in keys]
    return ok


def context_for(name: str, baseline: list[dict[str, Any]], cross: list[dict[str, Any]]) -> str:
    lines = ["Baseline detector results (open candidates):"]
    lines += [f"- [{f['severity']}] {f['detector']}: {f['observed'][:160]}"
              for f in baseline if f.get("status") == "candidate"][:25] or ["- none"]
    lines.append("Cross-paper matches involving this paper:")
    lines += [f"- {(f.get('extra') or {}).get('reuse_class') or 'undetermined'}: "
              f"{f['observed'][:200]}" for f in cross][:25] or ["- none"]
    return "\n".join(lines)


def investigate_set(papers: list[Any], cross: list[dict[str, Any]], out: Path,
                    seed: str | None = None, budget: int = 5,
                    screen_step: Step | None = None, deep_step: Step | None = None,
                    screen_steps: int = 12, deep_steps: int = 40,
                    meta: dict[str, PaperMeta] | None = None, refuter: Any = None,
                    agent_family: str | None = None) -> dict[str, Any]:
    """``papers`` are fingerprint ``Paper`` objects whose runs include the baseline."""
    inv = out / "agent"
    inv.mkdir(parents=True, exist_ok=True)
    handles = {p.name: PaperHandle.from_run(p.name, Path(p.res.out_dir)) for p in papers}
    lib = _load(inv / "library.json") or {}
    tb = Toolbox(handles, inv / "agent_log.jsonl", needs_path=inv / "needs.md",
                 library={k: Path(v) for k, v in lib.items()})   # keep the registered library
    tb.save(inv / "papers.json")
    by_doc = {h.doc_id: n for n, h in handles.items()}

    def on(name: str, fs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        doc = handles[name].doc_id
        return [f for f in fs if f.get("doc_id") == doc
                or any(a.get("doc_id") == doc for a in f.get("anchors", []))]

    screen_path, deep_path = inv / "agent_findings_screen.json", inv / "agent_findings_deep.json"

    incomplete: dict[str, Any] = _load(inv / "incomplete.json") or {"screen": [], "deep": []}
    screen_found: list[dict[str, Any]] = _load(screen_path) or []
    deep_found: list[dict[str, Any]] = _load(deep_path) or []
    baseline = {n: (_load(h.run_dir / "findings.json") or []) for n, h in handles.items()}
    from .identity import load as load_identities
    from .identity import reclassify

    cross = reclassify(cross, load_identities(inv), by_doc)
    changed = [f for f in cross if "identity_from_agent" in (f.get("extra") or {})]
    contexts = {n: context_for(n, baseline[n], on(n, cross)) for n in handles}
    # the set: every paper, and every approved library file by content (a file replaced under
    # the same name is a different input)
    manifest = sorted([h.doc_id for h in handles.values()]
                      + [f"{k}:{file_digest(v)}" for k, v in sorted(tb.library.items())])
    inputs = {n: input_hash(handles[n], baseline[n], on(n, cross), manifest) for n in handles}
    keys = {kind: {n: pass_key(kind, inputs[n]) for n in handles}
            for kind in ("screen", "deep")}
    tb.generations = keys
    (inv / "keys.json").write_text(json.dumps(keys, indent=1), "utf-8")
    stale: list[str] = []
    screened = _valid(inv / "screened.json", keys["screen"], stale, "screen", inv, tb)
    (inv / "screened.json").write_text(
        json.dumps({n: keys["screen"][n] for n in sorted(screened)}, indent=1), "utf-8")

    if screen_step is not None:
        for n in handles:
            if n in screened:
                continue
            res = run_loop(tb, n, screen_step, kind="screen", max_steps=screen_steps,
                           context=contexts[n])
            # earlier verified leads are kept (a rerun never erases them); new ones are tagged
            # with the generation that produced them
            for f in res.findings:
                f.extra["generation"] = keys["screen"][n]
            log_outcome_events(inv, n, res.rejected, res.findings)
            screen_found += [f.model_dump(mode="json") for f in res.findings]
            short = not pass_complete(inv, tb, "screen", n)[0]
            if res.stopped in ("budget", "error") or short:   # resumed on the next run
                incomplete["screen"] = sorted({*incomplete["screen"], n})
                incomplete.setdefault("why", {})[f"screen:{n}"] = (
                    "did not read every page" if short and res.stopped == "done"
                    else f"stopped ({res.stopped})")
            else:
                screened.add(n)
                incomplete["screen"] = [x for x in incomplete["screen"] if x != n]
            if res.errors:
                incomplete.setdefault("errors", []).extend(f"{n} (screen): {e}"
                                                           for e in res.errors)
        screen_path.write_text(json.dumps(screen_found, indent=1), "utf-8")
        (inv / "screened.json").write_text(
            json.dumps({n: keys["screen"][n] for n in sorted(screened)}, indent=1), "utf-8")

    facts = [PaperFacts(n, baseline=baseline[n], cross=on(n, cross),
                        screen=[f for f in screen_found if by_doc.get(f["doc_id"]) == n],
                        seed=(n == seed), screened=n in screened,
                        related=[r for r in [(meta or {}).get(n, PaperMeta()).relation]
                                 if r in RELATED
                                 and (meta or {}).get(n, PaperMeta()).tier
                                 not in ("unlikely", "provisional")])
             for n in handles]
    decisions = plan(facts, budget)
    deep_done = _valid(inv / "deep_done.json", keys["deep"], stale, "deep", inv, tb)
    # persist only what is valid now: a record that fails the gate is removed, not kept
    (inv / "deep_done.json").write_text(
        json.dumps({n: keys["deep"][n] for n in sorted(deep_done)}, indent=1), "utf-8")
    if deep_step is not None:
        for d in decisions:
            if d.status == "deep" and d.paper not in deep_done:
                res = run_loop(tb, d.paper, deep_step, kind="deep", max_steps=deep_steps,
                               context=contexts[d.paper])
                for f in res.findings:
                    f.extra["generation"] = keys["deep"][d.paper]
                log_outcome_events(inv, d.paper, res.rejected, res.findings)
                deep_found += [f.model_dump(mode="json") for f in res.findings]
                short = not pass_complete(inv, tb, "deep", d.paper)[0]
                if res.stopped in ("budget", "error") or short:   # resumed on the next run
                    incomplete["deep"] = sorted({*incomplete["deep"], d.paper})
                    incomplete.setdefault("why", {})[f"deep:{d.paper}"] = (
                        "did not read every page" if short and res.stopped == "done"
                        else f"stopped ({res.stopped})")
                else:
                    deep_done.add(d.paper)
                    incomplete["deep"] = [x for x in incomplete["deep"] if x != d.paper]
                if res.errors:
                    incomplete.setdefault("errors", []).extend(f"{d.paper} (deep): {e}"
                                                               for e in res.errors)
        deep_path.write_text(json.dumps(deep_found, indent=1), "utf-8")
        (inv / "deep_done.json").write_text(
            json.dumps({n: keys["deep"][n] for n in sorted(deep_done)}, indent=1), "utf-8")
    pending = 0
    if refuter is not None:   # AGT-08: a benign explanation for every agent issue
        for path, found in ((screen_path, screen_found), (deep_path, deep_found)):
            todo = [Finding.model_validate(f) for f in found]
            for n in handles:
                mine = [f for f in todo if by_doc.get(f.doc_id) == n and not f.refuter.model]
                if mine:
                    pages = {i: tb.page_text(n, i) for i in range(1, tb.n_pages(n) + 1)}
                    pending += refute(mine, refuter, tb.full_text(n), agent_family, pages)
                    from ..auditlog import event

                    for f in mine:
                        if f.refuter.contested:
                            event(inv, "contested", f.refuter.notes, paper=n,
                                  finding_id=f.finding_id)
            if todo:
                found[:] = [f.model_dump(mode="json") for f in todo]
                path.write_text(json.dumps(found, indent=1), "utf-8")
    (inv / "incomplete.json").write_text(json.dumps(incomplete), "utf-8")
    cov = coverage(inv, tb, passes=("screen", ""))   # what the screen read (hosted: untagged)
    why = incomplete.get("why", {})
    for d in decisions:   # a screen that ran out of steps or read too little found nothing yet
        if d.status in ("screen_found_nothing", "not_screened") and \
                d.paper in incomplete["screen"]:
            d.status = ("screen_partial" if why.get(f"screen:{d.paper}", "").startswith("did not")
                        else "screen_incomplete")
        elif d.status == "screen_found_nothing" and not cov[d.paper]["complete"]:
            d.status = "screen_partial"
    (inv / "plan.json").write_text(json.dumps([d.__dict__ for d in decisions], indent=1), "utf-8")
    _todo(inv, decisions, screened, deep_done, contexts, cross, by_doc)
    status = {d.paper: d.status for d in decisions}
    unanswered = {n: sorted(t.stem for t in (h.run_dir / "annotations" / "tasks").glob("*.json")
                            if not (h.run_dir / "annotations" / "answers" / t.name).exists())
                  for n, h in handles.items()}
    dups = duplicates(screen_found, deep_found)
    group = synthesize([GroupPaper(
        n, status[n],
        [Finding.model_validate(f) for f in baseline[n]
         + [g for g in screen_found + deep_found
            if by_doc.get(g["doc_id"]) == n and g["finding_id"] not in dups]],
        (meta or {}).get(n, PaperMeta()), handles[n].doc_id, stated_facts(tb, n))
        for n in handles], cross)
    (inv / "outcomes.json").write_text(json.dumps(outcomes(group, status, deep_done,
                                                           set(incomplete["screen"])
                                                           | set(incomplete["deep"])),
                                                  indent=1), "utf-8")
    return {"decisions": decisions, "screen_findings": screen_found, "group": group,
            "reclassified": changed, "duplicates": dups, "incomplete": incomplete,
            "unanswered": {n: v for n, v in unanswered.items() if v},
            "coverage": cov,
            "refuter_pending": pending, "refuter_ran": refuter is not None,
            "deep_findings": deep_found, "deep_done": sorted(deep_done), "stale": stale}


def _todo(inv: Path, decisions: list[Decision], screened: set[str], deep_done: set[str],
          contexts: dict[str, str], cross: list[dict[str, Any]] | None = None,
          by_doc: dict[str, str] | None = None) -> None:
    L = ["# Agent work for this paper set (agent-hosted mode)", "",
         "Rules and tool schemas: `paperaudit agent tools` (screen: `--screen`).",
         (f"Call tools with `paperaudit agent call {inv} TOOL --args '{{...}}'` and submit "
          f"issues with `paperaudit agent report {inv} issues.json --pass screen|deep "
          "--paper NAME`."),
         "Then run `paperaudit set run` again to update the plan.", ""]
    todo_screen = [d.paper for d in decisions if d.paper not in screened]
    todo_deep = [d.paper for d in decisions if d.status == "deep" and d.paper not in deep_done]
    L += ["## Screen these papers", ""] + [f"- {n}" for n in todo_screen] + ["" if todo_screen
                                                                               else "- none", ""]
    L += ["## Investigate these papers in depth", ""]
    for n in todo_deep:
        L += [f"### {n}", "", "```", contexts[n], "```", ""]
    if not todo_deep:
        L.append("- none")
    from .identity import item_key

    open_m = [f for f in cross or [] if (f.get("extra") or {}).get("reuse_class") is None
              and len(f.get("anchors", [])) >= 2]
    L += ["", "## Undetermined cross-paper matches", ""]
    if open_m:
        L += [("The rules could not tell whether these are the same experiment. If a paper "
               "states the item's identity (sample, set-up, data set, distance …) anywhere, "
               "record it for both sides with `record_identity` (quote must name the item); "
               "the next `set run` re-classifies the match."), ""]
        for f in open_m:
            sides = [f"{(by_doc or {}).get(a.get('doc_id', ''), '?')} "
                     f"{item_key(a.get('locator', '')) or a.get('locator', '')}"
                     for a in f["anchors"][:2]]
            L.append(f"- {' ↔ '.join(sides)}: {f['observed'][:140]}")
    else:
        L.append("- none")
    questions = sorted(p.stem for p in (inv / "annotations" / "tasks").glob("refute-*.json")
                    if not (inv / "annotations" / "answers" / p.name).exists())
    L += ["", "## Refuter questions (answer as the refuter, ideally another model family)", ""]
    if questions:
        L += [(f"Show one with `paperaudit tasks show {inv} ID`, answer with "
               f"`paperaudit tasks submit {inv} ID answer.json`. You may only contest an "
               "issue with reasons; you cannot remove it."), ""]
        L += [f"- {t}" for t in questions]
    else:
        L.append("- none")
    (inv / "AGENT_TODO.md").write_text("\n".join(L) + "\n", "utf-8")


def _stop_lines(stop: list[str] | None) -> list[str]:
    if stop is None:
        return []
    if stop:
        return [f"- expansion: stop suggested — {'; '.join(stop)}"]
    return [("- expansion: no stop rule met (expand further only with a trigger and a "
             "person's approval)")]


def summary_section(result: dict[str, Any], cross: list[dict[str, Any]],
                    stop: list[str] | None = None) -> list[str]:
    """A few lines at the top of CORPUS.md: what was done and what came out."""
    from collections import Counter

    st = Counter(LABEL[d.status] for d in result["decisions"])
    cls = Counter((f.get("extra") or {}).get("reuse_class") or "undetermined" for f in cross)
    contested = sum(bool((f.get("refuter") or {}).get("contested"))
                    for f in result["screen_findings"] + result["deep_findings"])
    n_dup = len(result.get("duplicates", {}))
    pats = [p for p in result["group"]["patterns"] if p.candidate]
    return ["## Summary", "",
            f"- papers: {len(result['decisions'])} — " + "; ".join(f"{v} {k}"
                                                              for k, v in st.most_common()),
            "- cross-paper matches: " + (", ".join(f"{v} {k}" for k, v in cls.most_common())
                                         or "none"),
            (f"- agent issues kept after code verification: "
             f"{len(result['screen_findings']) - n_dup} from screens (not counting "
             f"{n_dup} also found in depth), {len(result['deep_findings'])} from deep passes; "
             f"{contested} contested by the refuter"),
            f"- group-level candidate patterns: {len(pats)}",
            *_stop_lines(stop),
            "", "Everything below is a lead for a person to check, not a conclusion.", ""]


def report_json(result: dict[str, Any], cross: list[dict[str, Any]]) -> dict[str, Any]:
    """The set report in machine-readable form (CORPUS.json), next to CORPUS.md: every paper
    with its status, reasons, what agents read and its outcome; cross-paper matches; agent
    issues with their evidence and refuter notes; group-level patterns; and the open
    limitations (incomplete passes, unanswered tasks, stale passes). No conclusions about
    intent — the same leads as the Markdown report."""
    from .coverage import describe as _describe

    cov = result.get("coverage") or {}
    group = result["group"]
    return {
        "schema": "paperaudit.corpus/1",
        "papers": [{"paper": d.paper, "status": d.status, "status_label": LABEL[d.status],
                    "reasons": d.reasons,
                    "read_by_agents": _describe(cov[d.paper]) if d.paper in cov else None,
                    "deep_done": d.paper in result["deep_done"]}
                   for d in result["decisions"]],
        "cross_paper_matches": [{"finding_id": f.get("finding_id"),
                                 "detector": f.get("detector"),
                                 "reuse_class": (f.get("extra") or {}).get("reuse_class"),
                                 "observed": f.get("observed"),
                                 "anchors": f.get("anchors")} for f in cross],
        "agent_issues": [{"pass": kind, "finding_id": f["finding_id"], "doc_id": f["doc_id"],
                          "severity": f["severity"], "observed": f["observed"],
                          "evidence": (f.get("extra") or {}).get("evidence", []),
                          "verification_notes": (f.get("extra") or {}).get(
                              "verification_notes", []),
                          "refuter": f.get("refuter")}
                         for kind in ("screen", "deep")
                         for f in result[f"{kind}_findings"]],
        "group": {"candidate_patterns": [{"kind": p.kind, "papers": p.papers,
                                          "people": p.authors, "years": p.years,
                                          "directions": p.directions}
                                         for p in group["patterns"] if p.candidate],
                  "negatives": [gp.name for gp in group["negatives"]],
                  "shared_data": group.get("cross")},
        "limitations": {"incomplete": result.get("incomplete"),
                        "unanswered_tasks": result.get("unanswered"),
                        "stale_reruns": result.get("stale"),
                        "refuter_pending": result.get("refuter_pending"),
                        "refuter_ran": result.get("refuter_ran")},
    }


def plan_section(result: dict[str, Any]) -> list[str]:
    L = ["", "## Investigation plan (two tiers)", "",
         ("Every paper got the baseline detectors. Escalation rules decide which papers an "
          "agent investigates in depth; the screen can only add papers."), "",
         "| paper | status | reasons | read by agents |", "|---|---|---|---|"]
    for d in result["decisions"]:
        label = LABEL[d.status]
        if d.status == "deep" and d.paper in (result.get("incomplete") or {}).get("deep", []):
            label = "deep investigation stopped early (incomplete; resumes on the next run)"
        elif d.status == "deep" and d.paper not in result["deep_done"]:
            label = "selected for deep investigation (pending)"
        c = (result.get("coverage") or {}).get(d.paper)
        L.append(f"| {d.paper} | {label} | {', '.join(d.reasons) or '—'} | "
                 f"{describe(c) if c else '—'} |")
    for kind in ("screen", "deep"):
        fs = result[f"{kind}_findings"]
        L += ["", f"### Agent {kind} findings ({len(fs)}, verified by code)", ""]
        L += [f"- [{f['severity']}] {f['observed'][:240]}" + _refuted(f)
              + (f" — also found by the deep pass ({result['duplicates'][f['finding_id']]})"
                 if f["finding_id"] in result.get("duplicates", {}) else "") for f in fs] \
            or ["- none"]
    if result.get("reclassified"):
        L += ["", "### Cross-paper matches re-classified with agent-verified identities", ""]
        for f in result["reclassified"]:
            ex = f["extra"]
            facts = "; ".join(f"{k}: {' / '.join(v['a'])} vs {' / '.join(v['b'])}"
                              for k, v in ex["identity_from_agent"].items())
            L.append(f"- {ex.get('reuse_class_before') or 'undetermined'} → "
                     f"{ex.get('reuse_class') or 'undetermined'}: {f['observed'][:160]} "
                     f"({facts}; quotes in `agent/identities.json`)")
    inc = result.get("incomplete") or {}
    if result.get("unanswered"):
        L += ["", ("Understanding tasks never answered (the checks that need them did not run "
                   "for these papers; answer with `paperaudit tasks submit` and run again):")]
        L += [f"- {n}: {len(v)} ({', '.join(v[:5])}{' …' if len(v) > 5 else ''})"
              for n, v in sorted(result["unanswered"].items())]
    if result.get("stale"):
        L += ["", "Re-run because a prompt, tool, rule or the paper's context changed since "
              "the last pass: " + ", ".join(result["stale"]) + "."]
    if inc.get("errors"):
        L += ["", (f"Model errors during agent passes ({len(inc['errors'])}; a pass with "
                   f"{MAX_ERRORS} errors was abandoned and counts as incomplete):")]
        L += [f"- {e}" for e in inc["errors"][:10]]
    if inc.get("deep"):
        L += ["", "Deep passes that stopped early (step budget or errors; may be incomplete): "
              + ", ".join(sorted(set(inc["deep"]))) + "."]
    versions = sorted({(f.get("extra") or {}).get("prompt_version", "?")
                       for f in result["screen_findings"] + result["deep_findings"]})
    from .loop import PROMPT_VERSIONS

    L += ["", f"Prompts: deep `{PROMPT_VERSIONS['deep']}`, screen `{PROMPT_VERSIONS['screen']}`"
          + (f"; findings were produced with {', '.join(f'`{v}`' for v in versions)}"
             if versions else "") + "."]
    if not result["refuter_ran"]:
        L += ["", "Refuter: not run on agent issues (no refuter configured)."]
    elif result["refuter_pending"]:
        L += ["", f"Refuter: {result['refuter_pending']} agent issues await an answer."]
    labels = {d.paper: LABEL[d.status] for d in result["decisions"]}
    return L + group_section(result["group"], labels)


def _refuted(f: dict[str, Any]) -> str:
    r = f.get("refuter") or {}
    if not r.get("model"):
        return ""
    return (f" — refuter ({r['model']}): " + ("**contested**: " + r.get("notes", "")[:200]
                                              if r.get("contested") else
                                              "no benign explanation found"))
