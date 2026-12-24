"""Group-level synthesis (AGT-07) and paper metadata from the investigation step.

Which kinds of problem recur across papers and authors, which way they push, when, and which
papers show nothing (negative results stay in the report). A recurring kind is a *candidate*
pattern for a human to look at; it is never a conclusion about intent.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..models import Finding, Status
from ..review.triage import direction_summary, root_causes

# a problem at group level: a candidate or a confirmed inconsistency. "insufficient evidence"
# means a check could not be completed, which is not a problem kind (counted separately).
OPEN = (Status.candidate, Status.confirmed_inconsistency)
# relations to the seed that escalate, each with where it was established (investigate step,
# from Crossref/OpenAlex metadata and the papers' reference lists)
RELATED = {"cited_by_seed": "the seed cites it (reference list)",
           "cites_seed": "it cites the seed (reference list)",
           "same_lineage": "same first author as the seed within 3 years (bibliographic "
                           "metadata)"}


@dataclass
class PaperMeta:
    doi: str | None = None
    year: int | None = None
    author: str | None = None      # the group member through whom the paper was found
    relation: str | None = None    # relation to the seed's evidence (investigate step)
    found_by: str | None = None    # orcid | openalex | name: how the paper was attributed
    tier: str | None = None        # high | check | unlikely: confidence of the attribution


@dataclass
class GroupPaper:
    name: str
    status: str
    findings: list[Finding] = field(default_factory=list)
    meta: PaperMeta = field(default_factory=PaperMeta)
    doc_id: str = ""
    facts: set[str] = field(default_factory=set)   # stated identities, e.g. "material: X"


SUSPECT = ("P-strong", "P-candidate", "reporting_issue", "undetermined")


def load_meta(case: Path, papers: list[Any]) -> dict[str, PaperMeta]:
    """Metadata for each paper from ``investigate/candidates.yaml``.

    The paper's own DOI (from its first page) is authoritative: only a candidate with that
    exact DOI matches, and a paper whose DOI is known never takes another candidate's
    identity. Only a paper without a DOI may fall back to a DOI suffix in its file name, and
    only when exactly one candidate fits; that match is marked provisional."""
    from ..acquire.metadata import normalize_doi

    out = {p.name: PaperMeta(doi=p.doi) for p in papers}
    cfile = case / "investigate" / "candidates.yaml"
    if not cfile.exists():
        return out
    import yaml

    cands = (yaml.safe_load(cfile.read_text("utf-8")) or {}).get("candidates", [])
    by_doi = {normalize_doi(str(c.get("doi") or "")): c for c in cands if c.get("doi")}

    def meta(c: dict[str, Any], doi: str, provisional: bool) -> PaperMeta:
        return PaperMeta(doi=doi, year=c.get("year"), author=c.get("author"),
                         relation=c.get("relation"), found_by=c.get("found_by"),
                         tier="provisional" if provisional else c.get("tier"))

    for p in papers:
        own = normalize_doi(p.doi) if p.doi else ""
        if own:
            if own in by_doi:
                out[p.name] = meta(by_doi[own], own, False)
            continue   # a known DOI with no candidate: no attribution, never a fallback
        name = p.name.lower()
        fits = [d for d in by_doi if d and re.search(
            r"(?<![a-z0-9])" + re.escape(d.split("/")[-1]) + r"(?![a-z0-9])", name)]
        if len(fits) == 1:
            out[p.name] = meta(by_doi[fits[0]], fits[0], True)
    return out


def kind_of(f: Finding) -> str:
    if f.detector.startswith("agent."):
        return f"agent · {f.category.value}"
    return f.detector.split(".v")[0]


@dataclass
class Pattern:
    kind: str
    papers: list[str]
    authors: list[str]
    years: list[int]
    directions: dict[str, int]

    @property
    def candidate(self) -> bool:
        """Three papers, or two papers through two different people."""
        return len(self.papers) >= 3 or (len(self.papers) >= 2 and len(self.authors) >= 2)


def cross_summary(papers: list[GroupPaper], cross: list[dict[str, Any]]) -> dict[str, Any]:
    """Cross-paper matches seen at group level: pairs per class, whether a pair spans two
    people, and papers linked to two or more other papers (hubs)."""
    name = {gp.doc_id: gp for gp in papers if gp.doc_id}
    pairs: dict[str, set[tuple[str, str]]] = defaultdict(set)
    links: dict[str, set[str]] = defaultdict(set)
    across: set[tuple[str, str]] = set()
    for f in cross:
        cls = (f.get("extra") or {}).get("reuse_class") or "undetermined"
        gps = [name[a["doc_id"]] for a in f.get("anchors", []) if a.get("doc_id") in name]
        if cls not in SUSPECT or len({g.name for g in gps}) < 2:
            continue
        a, b = sorted({g.name for g in gps})[:2]
        pairs[cls].add((a, b))
        links[a].add(b)
        links[b].add(a)
        ga, gb = name_of(papers, a), name_of(papers, b)
        if ga.meta.author and gb.meta.author and ga.meta.author != gb.meta.author:
            across.add((a, b))
    return {"pairs": {c: sorted(pairs[c]) for c in SUSPECT if pairs[c]},
            "hubs": sorted(n for n, o in links.items() if len(o) >= 2),
            "across_people": sorted(across)}


def name_of(papers: list[GroupPaper], n: str) -> GroupPaper:
    return next(gp for gp in papers if gp.name == n)


def synthesize(papers: list[GroupPaper], cross: list[dict[str, Any]] | None = None
               ) -> dict[str, Any]:
    by_kind: dict[str, list[tuple[GroupPaper, list[Finding]]]] = defaultdict(list)
    for gp in papers:
        groups: dict[str, list[Finding]] = defaultdict(list)
        for f in gp.findings:
            if f.status in OPEN and "papers" not in f.extra:   # cross-paper matches: own section
                groups[kind_of(f)].append(f)
        for k, fs in groups.items():
            by_kind[k].append((gp, fs))
    patterns = []
    for k, hits in by_kind.items():
        if len(hits) < 2:
            continue
        fs = [f for _, g in hits for f in g]
        patterns.append(Pattern(
            kind=k, papers=[gp.name for gp, _ in hits],
            authors=sorted({gp.meta.author for gp, _ in hits if gp.meta.author}),
            years=sorted({gp.meta.year for gp, _ in hits if gp.meta.year}),
            directions=direction_summary(root_causes(fs))))
    patterns.sort(key=lambda p: (not p.candidate, -len(p.papers), p.kind))
    cs = cross_summary(papers, cross or [])
    in_pairs = {n for ps in cs["pairs"].values() for pair in ps for n in pair}
    negatives = [gp for gp in papers if gp.name not in in_pairs
                 and not any(f.status in OPEN for f in gp.findings)]
    incomplete = {gp.name: sum(f.status == Status.insufficient_evidence for f in gp.findings)
                  for gp in papers}
    problem = {gp.name for gp in papers
               if gp.name in in_pairs or any(f.status in OPEN for f in gp.findings)}
    people: dict[str, list[str]] = defaultdict(list)
    for gp in papers:
        people[gp.meta.author or "unknown"].append(gp.name)
    by_fact: dict[str, list[str]] = defaultdict(list)
    for gp in papers:
        for fact in gp.facts:
            by_fact[fact].append(gp.name)
    concentration = sorted(
        ((fact, sorted(n for n in ns if n in problem), sorted(n for n in ns if n not in problem))
         for fact, ns in by_fact.items() if sum(n in problem for n in ns) >= 2),
        key=lambda t: (-len(t[1]), len(t[2]), t[0]))
    return {"patterns": patterns, "negatives": negatives, "papers": papers,
            "cross": cs, "incomplete": incomplete, "problem": problem,
            "people": dict(people), "concentration": concentration}


def outcomes(syn: dict[str, Any], status: dict[str, str], deep_done: set[str],
             incomplete: set[str] | None = None) -> dict[str, dict[str, Any]]:
    """Per paper: whether anything was found and how deeply it was checked (INV-05 reads this:
    only papers that were at least screened can count towards a clean streak)."""
    out = {}
    for gp in syn["papers"]:
        if gp.name in syn["problem"]:
            o = "issues"
        elif gp.name in (incomplete or set()):
            o = "incomplete"                       # stopped early: never counts as clean
        elif gp.name in deep_done:
            o = "nothing_found_deep"
        elif status.get(gp.name) == "screen_found_nothing":   # screen_incomplete stays out
            o = "nothing_found_screen"
        else:
            o = "baseline_only"
        out[gp.name] = {"doi": gp.meta.doi, "outcome": o}
    return out


def group_section(syn: dict[str, Any], labels: dict[str, str]) -> list[str]:
    L = ["", "## Group level", "",
         ("Problem kinds open in two or more papers. A *candidate pattern* (three papers, or two "
          "found through different people) is for a human to examine; it says nothing about "
          "intent. Direction counts root causes by whether they favour the authors' result."),
         ""]
    pats = syn["patterns"]
    if pats:
        L += ["| kind | papers | people | years | favours / against / mixed / unknown | |",
              "|---|---|---|---|---|---|"]
        for p in pats:
            d = p.directions
            L.append(f"| `{p.kind}` | {', '.join(p.papers)} | {', '.join(p.authors) or '—'} | "
                     f"{', '.join(map(str, p.years)) or '—'} | {d['favours']} / {d['against']}"
                     f" / {d['mixed']} / {d['unknown']} | "
                     f"{'**candidate pattern**' if p.candidate else ''} |")
    else:
        L.append("No problem kind is open in more than one paper.")
    cs = syn.get("cross") or {}
    if cs.get("pairs"):
        L += ["", "### Shared data across papers", ""]
        L += [f"- {c}: {len(ps)} pair(s) — " + "; ".join(f"{a} & {b}" for a, b in ps)
              for c, ps in cs["pairs"].items()]
        if cs["hubs"]:
            L.append("- linked to two or more other papers: " + ", ".join(cs["hubs"]))
        if cs["across_people"]:
            L.append("- pairs found through different people: "
                     + "; ".join(f"{a} & {b}" for a, b in cs["across_people"]))
    rel = [gp for gp in syn["papers"] if gp.meta.relation or gp.meta.found_by]
    if rel:
        L += ["", "### Relations to the seed (with provenance)", "",
              ("Established in the investigate step from bibliographic metadata and reference "
               "lists. 'found by name only' attributions are uncertain; a relation is a reason "
               "to look, not evidence about who did what."), "",
              "| paper | relation | attribution | confidence |", "|---|---|---|---|"]
        L += [f"| {gp.name} | {RELATED.get(gp.meta.relation or '', gp.meta.relation or '—')} | "
              f"{ {'orcid': 'same ORCID', 'openalex': 'OpenAlex author id', 'name': 'name only'}.get(gp.meta.found_by or '', gp.meta.found_by or '—')} | "
              f"{gp.meta.tier or '—'} |" for gp in rel]
    people = {k: v for k, v in (syn.get("people") or {}).items() if k != "unknown"}
    if people:
        L += ["", "### By person (the group member each paper was found through)", "",
              "| person | papers | with problems |", "|---|---:|---:|"]
        L += [f"| {k} | {len(v)} | {sum(n in syn['problem'] for n in v)} |"
              for k, v in sorted(people.items())]
    if syn.get("concentration"):
        L += ["", "### Stated identities shared by papers with problems", "",
              ("Materials and conditions the papers themselves state. A fact shared by several "
               "papers with problems and few without may point to one sample, set-up or data "
               "set; it is a lead, not a finding."), ""]
        L += [f"- {fact}: with problems {', '.join(w)}; without {', '.join(wo) or 'none'}"
              for fact, w, wo in syn["concentration"][:15]]
    years = sorted({gp.meta.year for gp in syn["papers"] if gp.meta.year})
    if years:
        L += ["", "### Timeline", ""]
        for y in years:
            row = [f"{gp.name} ({sum(f.status in OPEN for f in gp.findings)} open)"
                   for gp in syn["papers"] if gp.meta.year == y]
            L.append(f"- {y}: {', '.join(row)}")
    L += ["", "### Papers with no open findings and no shared data (negative results)", ""]
    inc = syn.get("incomplete") or {}
    L += [f"- {gp.name} — {labels.get(gp.name, gp.status)}"
          + (f"; {gp.meta.relation}" if gp.meta.relation else "")
          + (f"; {inc[gp.name]} check(s) could not be completed (insufficient evidence)"
             if inc.get(gp.name) else "") for gp in syn["negatives"]]
    if not syn["negatives"]:
        L.append("- none")
    L.append("")
    L.append("How far each paper was examined is in the plan table: no open findings after the "
             "baseline alone is weaker than after a deep investigation.")
    return L
