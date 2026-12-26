"""Match baseline numbers against the cited paper's own tables (task PRV-02, one hop).

For every table row (or column) in the audited paper that cites another paper, the row's
numbers are looked up in the cited paper's tables, character for character at the printed
precision. Outcomes:

* ``copied``            — all numbers appear in one row of a cited table, in order;
* ``misassigned_rows``  — they do, but that row belongs to a different method than the one
                          named in the audited paper (labels compared loosely);
* ``partial``           — some numbers found, not as one row (different setting, rounding);
* ``not_found``         — none found: run by the authors, or taken from elsewhere.

Two refinements of ``copied`` (setting alignment):

* ``copied_claimed_rerun`` — the numbers are the cited paper's own, but the audited paper says
                          the baselines were re-run / re-implemented / re-trained (major);
* ``protocol_mismatch`` — the numbers are copied, but the two tables' captions state different
                          settings (dataset, temperature, distance, material) (minor): the
                          comparison may not be like for like.

The P questions are answered where the data allow: ``disclosed`` (a citation is present) and
``identity_consistent`` (labels agree). Everything else stays for review.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from ..extract.tables import Table
from ..models import Anchor, Category, Finding, PQuestions, Severity, Status
from .references import BaselineCitation


def _clean(raw: str) -> str:
    return raw.replace("−", "-").replace(" ", "")


def _label(text: str) -> str:
    text = re.sub(r"\[[^\]]*\]", "", text)
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _vector(table: Table, key: str, where: str) -> list[tuple[str, str]]:
    """(column or row label, raw) of the numeric cells of a row or column."""
    if where == "column":
        c = table.columns.index(key)
        return [(r.key, _clean(r.cells[c].raw)) for r in table.rows
                if c < len(r.cells) and r.cells[c].status == "ok" and r.cells[c].value is not None]
    row = next(r for r in table.rows if r.key == key)
    return [(table.columns[c.col], _clean(c.raw)) for c in row.cells[1:]
            if c.status == "ok" and c.value is not None]


@dataclass
class Match:
    outcome: str
    source_table: str | None
    source_row: str | None
    found: int
    total: int


def match_row(values: list[str], method: str, cited: list[Table]) -> Match:
    informative = [v for v in values if len(re.sub(r"\D", "", v).lstrip("0")) >= 2]
    if not informative:
        return Match("untestable", None, None, 0, len(values))
    best: tuple[int, Table | None, str | None] = (0, None, None)
    all_cells: set[str] = set()
    for t in cited:
        for r in t.rows:
            raws = [_clean(c.raw) for c in r.cells[1:] if c.value is not None]
            all_cells.update(raws)
            hit = sum(v in raws for v in informative)
            if hit > best[0]:
                best = (hit, t, r.key)
    found_anywhere = sum(v in all_cells for v in informative)
    hit, src, row = best
    n = len(informative)
    if hit == n and src is not None and row is not None:
        same = _label(method) and (_label(method) in _label(row) or _label(row) in _label(method))
        return Match("copied" if same else "misassigned_rows", src.id, row, hit, n)
    if found_anywhere:
        return Match("partial", src.id if src else None, row, found_anywhere, n)
    return Match("not_found", None, None, 0, n)


RERUN = re.compile(r"\b(re-?(?:ran|run|implemented|implement|trained|train|produced|evaluated)|"
                   r"reproduced|retrained|our (?:own )?implementation|we (?:ran|trained|"
                   r"implemented|evaluated) (?:all |the |each )?(?:baselines?|compared methods|"
                   r"competing methods|methods))\b", re.IGNORECASE)
DATASET = re.compile(r"\b(?:on|for|of|using)\s+(?:the\s+)?([A-Z][\w.-]*[\w])\s+"
                     r"(?:dataset|data set|benchmark|test set|corpus)\b")


def setting(caption: str) -> dict[str, set[str]]:
    """Settings a caption states: identity facts plus a named dataset."""
    from ..detectors.identity import facts

    out = facts(caption or "")
    out["dataset"] = {m.group(1).lower() for m in DATASET.finditer(caption or "")}
    return out


def setting_mismatch(a: str, b: str) -> dict[str, tuple[list[str], list[str]]]:
    from ..detectors.identity import _overlap

    sa, sb = setting(a), setting(b)
    return {k: (sorted(sa[k]), sorted(sb[k])) for k in sa
            if sa[k] and sb.get(k) and not _overlap(sa[k], sb[k])}


def rerun_claim(text: str) -> str | None:
    """A sentence saying the baselines were re-run by the authors."""
    for sent in re.split(r"(?<=[.!?])\s+", (text or "").replace("\n", " ")):
        if RERUN.search(sent) and re.search(r"baseline|compared|competing|method|model",
                                            sent, re.IGNORECASE):
            return sent.strip()
    return None


def provenance_findings(doc_id: str, tables: list[Table], cites: list[BaselineCitation],
                        cited_tables: dict[str, list[Table]], text: str = "") -> list[Finding]:
    """One finding per cited baseline row whose source paper's tables are available."""
    by_id = {t.id: t for t in tables}
    rerun = rerun_claim(text)
    out = []
    for bc in cites:
        sources = [x for ref in bc.refs for x in cited_tables.get(ref, [])]
        if not sources:
            continue
        t = by_id[bc.table]
        vec = _vector(t, bc.row, bc.where)
        m = match_row([v for _, v in vec], bc.row, sources)
        if m.outcome in ("untestable",):
            continue
        detail: dict[str, object] = {}
        mism: dict[str, tuple[list[str], list[str]]] = {}
        if m.outcome == "copied":
            src = next((x for x in sources if x.id == m.source_table), None)
            mism = setting_mismatch(t.caption, src.caption if src else "")
            if rerun:
                m.outcome, detail = "copied_claimed_rerun", {"rerun_sentence": rerun[:300]}
            elif mism:
                m.outcome, detail = "protocol_mismatch", {"settings": mism}
        note = ""
        if m.outcome == "copied_claimed_rerun" and rerun:
            note = f"; the text says baselines were re-run: “{rerun[:160]}”"
        elif m.outcome == "protocol_mismatch":
            note = "; captions state different settings: " + "; ".join(
                f"{k} {a} vs {b}" for k, (a, b) in mism.items())
        sev = {"copied": Severity.info, "misassigned_rows": Severity.major,
               "copied_claimed_rerun": Severity.major, "protocol_mismatch": Severity.minor,
               "partial": Severity.minor, "not_found": Severity.info}[m.outcome]
        status = Status.explained_benign if m.outcome == "copied" else Status.candidate
        pq = PQuestions(disclosed=True,
                        identity_consistent={"copied": True, "copied_claimed_rerun": True,
                                             "misassigned_rows": False,
                                             "protocol_mismatch": False}.get(m.outcome),
                        role="control")
        refs = ", ".join(f"[{r}]" for r in bc.refs)
        out.append(Finding(
            finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=doc_id, category=Category.provenance,
            status=status, severity=sev, detector="provenance.baseline_match.v1",
            anchors=[Anchor(doc_id=doc_id, page=t.pages[0],
                            locator=f"{t.id}, {bc.where} {bc.row!r}", verbatim=bc.row)],
            observed=(f"{bc.row} cites {refs}; {m.found} of {m.total} numbers found in the cited "
                      f"paper" + (f" ({m.source_table}, row {m.source_row!r})"
                                  if m.source_row else "")
                      + note),
            expected={"copied": "values match the cited row (reuse disclosed by citation)",
                      "misassigned_rows": "values should come from the row of the same method",
                      "partial": "all values found in the cited row, or the difference explained",
                      "not_found": "values reproduced from the cited paper, or stated as re-run",
                      "copied_claimed_rerun": "re-run baselines give numbers of their own, or "
                                              "the text says they were taken from the source",
                      "protocol_mismatch": "baseline numbers obtained under the same setting "
                                           "as the audited paper's table"}[m.outcome],
            p_questions=pq,
            benign_explanations_tried=(
                ["different settings in the source (dataset split, resolution, version)"]
                if m.outcome in ("partial", "not_found") else []),
            missing=["read the cited paper's setting for this method",
                     "does the text say the baselines were re-run?"],
            extra={"outcome": m.outcome, "refs": bc.refs, **detail},
        ))
    return out
