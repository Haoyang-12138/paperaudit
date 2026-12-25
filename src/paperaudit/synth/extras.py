"""Report add-ons: DOI validation (ACQ-07), raw-data request draft (SYN-05), ledger CSV export
(LED-03) and hidden-instruction detection in paper text (LLM-05)."""

from __future__ import annotations

import csv
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from ..models import Anchor, Category, Finding, Severity, Status

DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>|\]]+", re.IGNORECASE)


# ── ACQ-07: every DOI in a report must come from a fetched document or metadata cache ──

def known_dois(*sources: str | Path) -> set[str]:
    """DOIs that occur in fetched material: paper text (str), cached responses (directories)."""
    out: set[str] = set()
    for s in sources:
        if isinstance(s, Path):
            texts = ([q.read_text("utf-8", "ignore") for q in s.rglob("*") if q.is_file()
                      and q.suffix in (".json", ".txt", ".md", ".yaml", ".jsonl")]
                     if s.is_dir() else [])
        else:
            texts = [s]
        from ..provenance.references import dois_in

        for t in texts:
            out |= {d.rstrip(".,;)").lower() for d in DOI.findall(t)}
            # a DOI broken at a line end is known in its joined form too
            out |= {d.lower() for d in dois_in(t)}
    return out


def unknown_dois(report_text: str, known: set[str]) -> list[str]:
    return sorted({d.rstrip(".,;)").lower() for d in DOI.findall(report_text)} - known)


# ── SYN-05: a polite, checkable request for raw data (draft only, never sent) ──

ACCUSATORY = re.compile(r"\b(fraud|fabricat|falsif|misconduct|manipulat|cheat|fake)\w*",
                        re.IGNORECASE)


LETTER_DECISIONS = ("confirmed", "needs_raw_data")
SEVERE = ("minor", "major", "critical")


def letter_items(findings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    """Points worth raising with authors, and which selection was used.

    Findings a person marked ``confirmed`` or ``needs_raw_data`` are used when there are any.
    Otherwise open candidates of at least minor severity; ``insufficient_evidence`` leads are
    never put to authors.
    """
    reviewed = [f for f in findings
                if (f.get("human_review") or {}).get("decision") in LETTER_DECISIONS]
    if reviewed:
        return reviewed, "reviewed"
    return [f for f in findings if f.get("status") == "candidate"
            and f.get("severity") in SEVERE], "unreviewed"


def data_request(findings: list[dict[str, Any]], title: str | None = None) -> str:
    items, basis = letter_items(findings)
    lines = []
    if basis == "unreviewed":
        lines += [("[DRAFT NOTE — delete before sending: no finding has been reviewed yet; "
                   "these are unreviewed candidates. Review them first "
                   "(paperaudit review decide).]"), ""]
    lines += [f"Subject: Question about the data in \"{title or '[paper title]'}\"", "",
              "Dear authors,", "",
              ("While reading your paper I tried to reproduce some of the reported numbers and "
               "could not reconcile a few of them. I may well have misread something, so I "
               "would be grateful for your help with the points below."), ""]
    if not items:
        lines += ["[No points selected: nothing to ask yet.]", ""]
    for i, f in enumerate(items, 1):
        where = "; ".join(a.get("locator", "") for a in f.get("anchors", []))[:200]
        pages = sorted({a.get("page") for a in f.get("anchors", []) if a.get("page")})
        if pages:
            where += f" (p. {', '.join(str(p) for p in pages)})"
        obs = ACCUSATORY.sub("[…]", str(f.get("observed", "")))
        exp = str(f.get("expected", "")).strip()
        lines += [f"{i}. {where}: {obs}"]
        if exp and exp != "—":
            lines += [f"   I expected {exp}."]
        lines += [("   Could you tell me how this value was obtained, or point me to the data "
                   "behind it?"), ""]
    lines += [("If the raw data files (and the analysis scripts) behind these results are "
               "available, they would let me check this directly."), "", "Kind regards,", ""]
    return "\n".join(lines)


# ── LED-03: ledger tables as CSV ──

def export_ledger_csv(ledger: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    with sqlite3.connect(ledger) as conn:
        for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            cur = conn.execute(f'SELECT * FROM "{name}"')
            path = out_dir / f"{name}.csv"
            with path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow([d[0] for d in cur.description])
                w.writerows(cur)
            written.append(path)
    return written


# ── LLM-05: instructions aimed at reviewers or AI tools hidden in the paper ──

HIDDEN = re.compile(
    r"(ignore (all |any )?(previous|prior|above) instructions|as an? (ai|language model)|"
    r"(llm|ai|language model|chatgpt|reviewer)s?,? (please )?(should|must|give|rate|recommend|"
    r"only output|output only)|give (a )?positive review|recommend accept(ance)?|"
    r"do not (mention|highlight) (any )?(weakness|negative))", re.IGNORECASE)


def hidden_instructions(doc_id: str, text: str) -> list[Finding]:
    out = []
    for m in HIDDEN.finditer(text):
        s = max(0, m.start() - 120)
        out.append(Finding(
            finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=doc_id, category=Category.other,
            status=Status.candidate, severity=Severity.major,
            detector="text.hidden_instructions.v1",
            anchors=[Anchor(doc_id=doc_id, locator="text", verbatim=text[s:m.end() + 120])],
            observed=f"text addressed to reviewers/AI tools: “{m.group(0)}”",
            expected="a paper does not instruct its reviewers or AI tools",
            benign_explanations_tried=[], missing=[("is the text visible on the page (font "
                                                    "colour/size)? check the render")],
            extra={"match": m.group(0)}))
    return out


TINY_PT = 1.5


def _white(color: Any) -> bool:
    if not isinstance(color, (list, tuple)) or not color:
        return False
    vals = [float(v) for v in color if isinstance(v, (int, float))]
    if len(vals) == 4:                       # CMYK: no ink
        return all(v <= 0.02 for v in vals)
    return bool(vals) and all(v >= 0.98 for v in vals)


def invisible_runs(pdf: Path, pages: list[Any] | None = None) -> list[tuple[int, str, str]]:
    """Runs of text a reader cannot see: white fill, under 1.5 pt, or invisible rendering
    (text render mode 3 reaches pdfplumber as no fill colour). Returns (page, why, text)."""
    import pdfplumber

    out: list[tuple[int, str, str]] = []
    if pages is None:
        with pdfplumber.open(str(pdf)) as doc:
            return invisible_runs(pdf, list(doc.pages))
    for pno, page in enumerate(pages, 1):
        runs: list[tuple[str, list[str]]] = []
        for ch in page.chars:
            if ch.get("size", 10) < TINY_PT:
                why = "tiny"
            elif _white(ch.get("non_stroking_color")):
                why = "white"
            else:
                why = ""
            if runs and runs[-1][0] == why:
                runs[-1][1].append(ch.get("text") or "")
            else:
                runs.append((why, [ch.get("text") or ""]))
        for why, chars in runs:
            text = "".join(chars).strip()
            if why and len(re.sub(r"[^A-Za-z]", "", text)) >= 15:
                out.append((pno, why, text))
    return out


def hidden_text(doc_id: str, pdf: Path, pages: list[Any] | None = None) -> list[Finding]:
    """Text a reader cannot see (white or tiny) that addresses reviewers or AI tools. Invisible
    text without such wording (labels drawn white on a dark figure) is not reported."""
    out = []
    for page, why, text in invisible_runs(pdf, pages):
        flat = re.sub(r"\s+", " ", text)
        m = HIDDEN.search(flat)
        if not m:
            continue
        out.append(Finding(
            finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=doc_id, category=Category.other,
            status=Status.candidate, severity=Severity.major,
            detector="text.hidden_text.v1",
            anchors=[Anchor(doc_id=doc_id, page=page, locator=f"page {page}, {why} text",
                            verbatim=flat[:300])],
            observed=(f"text a reader cannot see ({'white' if why == 'white' else 'under 1.5 pt'})"
                      f" addresses reviewers/AI tools: “{m.group(0)}”"),
            expected="a paper does not hide instructions for its reviewers or AI tools",
            benign_explanations_tried=["only invisible text with instruction wording is reported"],
            missing=["confirm on the page render that the text is invisible"],
            extra={"match": m.group(0), "how": why}))
    return out


def stop_reasons(edges_path: Path, clean_streak: int = 5,
                 outcomes_path: Path | None = None) -> list[str]:
    """INV-05 stop rules from expansion_edge.jsonl outcomes.

    A paper counts towards the clean streak only if the last set run found nothing in it *and*
    it was at least screened by an agent (``work/set/agent/outcomes.json``); papers that only
    got the baseline are not clean."""
    if not edges_path.exists():
        return []
    edges = [json.loads(x) for x in edges_path.read_text("utf-8").splitlines() if x.strip()]
    outcomes = [str(e.get("outcome", "")) for e in edges]
    reasons = []
    found: dict[str, str] = {}
    if outcomes_path is not None and outcomes_path.exists():
        found = {str(v.get("doi") or "").lower(): v["outcome"]
                 for v in json.loads(outcomes_path.read_text("utf-8")).values() if v.get("doi")}
    checked = [found[str(e.get("to_doc", "")).lower()] for e in edges
               if str(e.get("to_doc", "")).lower() in found]
    tail = checked[-clean_streak:]
    if len(tail) == clean_streak and all(o.startswith("nothing_found") for o in tail):
        reasons.append(f"last {clean_streak} expanded papers were screened or investigated "
                       "and nothing was found")
    tail = outcomes[-clean_streak:]
    if len(tail) == clean_streak and all(o.startswith("clean") for o in tail):
        reasons.append(f"last {clean_streak} expanded papers were clean")
    if edges and all(o in ("needs_file", "not_found") for o in outcomes[-3:]):
        reasons.append("the last papers could not be obtained: only raw data / files can "
                       "answer the open questions")
    return reasons
