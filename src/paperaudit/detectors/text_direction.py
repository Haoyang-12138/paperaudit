"""Directional statements checked against the table they cite (DET-07, direction v1).

A sentence such as "In Table 2, the proposed method has a lower error than Baseline" makes a
claim the table can check. The detector flags it only when everything is unambiguous:

* the sentence names exactly one row of the table before the comparative word and exactly one
  after "than";
* it cites that table, or cites no source at all and the paper has a single extracted table
  (a sentence citing a table or figure that was not extracted is never checked against another);
* the column it compares is named in the sentence ("higher speed" with no speed column is not
  checked against an error column);
* the comparison is asserted, not negated or conditional ("does not have a higher …", "if …",
  "whether …" are not checked);
* both cells were read with status ok, and the printed values contradict the stated direction
  beyond their printed precision, both as signed values and as magnitudes (negative numbers
  such as rate savings make "larger" ambiguous, so a contradiction only under one reading is
  not reported).

Anything else is not counted as tested. Wording such as "better"/"worse" depends on the
metric's direction and is not checked here.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from ..models import Anchor, Category, Finding, Severity, Status
from .tablekit import cell_interval
from .text_refs import REF, SENT, _prose, _source_key

LOWER = {"lower", "smaller", "less", "fewer", "reduced"}
HIGHER = {"higher", "larger", "greater", "more", "increased"}
COMPARE = re.compile(r"\b(" + "|".join(sorted(LOWER | HIGHER)) + r")\b(?P<mid>[^.;]{0,60}?)"
                     r"\bthan\b", re.IGNORECASE)
UNIT_TAIL = re.compile(r"\s*\([^)]*\)\s*$")
NEGATED = re.compile(r"\b(not|no|never|neither|nor|without|cannot|hardly|barely|if|whether|"
                     r"unless|would|could|might|may|expected|assum\w*|suppos\w*)\b|n't",
                     re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"-\n(?=[a-z])", "", text).replace("\n", " ")
    return [s for s in SENT.split(flat) if COMPARE.search(s) and _prose(s)]


def _mentions(names: list[str], text: str) -> list[str]:
    """Names that occur in ``text`` as whole words (longest first; a name inside a longer
    matched name does not count separately)."""
    hits: list[str] = []
    for n in sorted({x for x in names if len(x.strip()) >= 3}, key=len, reverse=True):
        pat = r"(?<!\w)" + re.escape(n.strip()) + r"(?!\w)"
        if re.search(pat, text, re.IGNORECASE) and not any(n.lower() in h.lower() for h in hits):
            hits.append(n)
    return hits


QUALIFIED = re.compile(r"^\s*[<>≤≥⩽⩾~∼≈≲≳]|±|\+/-|\d\(\d+\)\s*$")


def _numeric_columns(table: Any) -> list[int]:
    cols = []
    for j in range(1, len(table.columns)):
        vals = [r.cells[j] for r in table.rows if j < len(r.cells)]
        if vals and sum(c.status == "ok" and c.value is not None for c in vals) >= len(vals) / 2:
            cols.append(j)
    return cols


def apply(doc_id: str, text: str, tables: list[Any]) -> tuple[list[Finding], int]:
    """Findings, and the number of statements actually checked against a table."""
    tables = [t for t in tables if t.status == "ok" and t.rows]
    out: list[Finding] = []
    tested = 0
    for s in _sentences(text):
        cited = {_source_key(m.group(1), m.group(2)) for m in REF.finditer(s)}
        for t in tables:
            tid = re.sub(r"\s+", " ", str(t.id))
            if cited and tid not in cited:
                continue        # it names another source: never substitute this one
            if not cited and len(tables) > 1:
                continue
            for m in COMPARE.finditer(s):
                if NEGATED.search(s[: m.start()]):
                    continue        # negated, conditional or hypothetical: not an assertion
                left = _mentions([r.key for r in t.rows], s[: m.start()])
                after = s[m.end():]
                right = _mentions([r.key for r in t.rows], re.split(r"[,;]", after, maxsplit=1)[0])
                if len(left) != 1 or len(right) != 1 or left[0] == right[0]:
                    continue
                labels = {j: UNIT_TAIL.sub("", str(t.columns[j])) for j in _numeric_columns(t)}
                # the compared quantity is the one named between the comparative and "than"
                # (or right before the comparative); it must be a column of this table
                metric_zone = s[max(0, m.start() - 40): m.end()]
                named = [j for j, lab in labels.items() if _mentions([lab], metric_zone)]
                if len(named) != 1:
                    continue
                col = named[0]
                ra = next(r for r in t.rows if r.key == left[0])
                rb = next(r for r in t.rows if r.key == right[0])
                if col >= len(ra.cells) or col >= len(rb.cells):
                    continue
                ca, cb = ra.cells[col], rb.cells[col]
                if ca.status != "ok" or cb.status != "ok" or ca.value is None or cb.value is None:
                    continue
                if QUALIFIED.search(ca.raw) or QUALIFIED.search(cb.raw):
                    continue        # a bound or a value with an uncertainty: not comparable
                ia, ib = cell_interval(ca), cell_interval(cb)
                if ia is None or ib is None:
                    continue
                tested += 1
                word = m.group(1).lower()
                # display intervals (exponent-scaled: 2.0e-3 is ±5e-5) must be separated in
                # the wrong direction, under signed and magnitude readings both
                def mag(iv: Any) -> tuple[Any, Any]:
                    lo = 0 if iv[0] <= 0 <= iv[1] else min(abs(iv[0]), abs(iv[1]))
                    return lo, max(abs(iv[0]), abs(iv[1]))

                mag_a, mag_b = mag(ia), mag(ib)
                if word in LOWER:
                    contra = ia[0] > ib[1] and mag_a[0] > mag_b[1]
                else:
                    contra = ia[1] < ib[0] and mag_a[1] < mag_b[0]
                if not contra:
                    continue
                out.append(Finding(
                    finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=doc_id,
                    category=Category.numeric_inconsistency, status=Status.candidate,
                    severity=Severity.minor, detector="consistency.text_direction.v1",
                    anchors=[Anchor(doc_id=doc_id, locator=f"text citing {tid}",
                                    verbatim=s[:300]),
                             Anchor(doc_id=doc_id,
                                    locator=f"{tid} / {ra.key} / {t.columns[col]}",
                                    verbatim=ca.raw),
                             Anchor(doc_id=doc_id,
                                    locator=f"{tid} / {rb.key} / {t.columns[col]}",
                                    verbatim=cb.raw)],
                    observed=(f"the text says {ra.key} is {word} than {rb.key} in "
                              f"{labels[col]!r}; {tid} prints {ca.raw} and {cb.raw}"),
                    expected="a directional statement agrees with the table it cites",
                    benign_explanations_tried=["printed precision of both cells",
                                               ("sign convention (signed and magnitude "
                                                "readings both contradict)")],
                    missing=["does the sentence refer to another column, condition or table?",
                             "check against the page render"],
                    extra={"table": tid, "rows": [ra.key, rb.key], "column": t.columns[col],
                           "word": word},
                ))
    return out, tested
