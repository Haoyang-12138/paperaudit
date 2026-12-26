"""recompute.confusion — accuracy, recall and precision recomputed from a printed confusion matrix.

A table whose caption says "confusion matrix" and whose row labels name the same classes as
its columns holds a k×k block of counts. From it:

* per-class recall = diagonal / row sum, precision = diagonal / column sum (a matrix may put
  true classes in rows or in columns, so a printed score is accepted if either orientation
  gives it);
* overall accuracy = trace / total, compared with an accuracy printed in the table (an
  "Accuracy"/"OA" cell) or in the caption.

Only count matrices are recomputed: a row- or column-normalised matrix (rows summing to 100 or
1) has lost the class sizes, so overall accuracy cannot be derived and is not tested. Printed
scores are compared at their printed precision; a mismatch is minor (DOM-03).
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from ...models import Category, DetectorRun, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import Interval, cell_anchor, cell_interval, gap, make_run, new_finding

CONFUSION = re.compile(r"confusion\s+matri(x|ces)", re.IGNORECASE)
RECALL = re.compile(r"^\s*(recall|sensitivity|TPR|PA|producer'?s? acc\w*|class acc\w*|"
                    r"acc(uracy)?)\b", re.IGNORECASE)
PRECISION = re.compile(r"^\s*(precision|PPV|UA|user'?s? acc\w*)\b", re.IGNORECASE)
OVERALL = re.compile(r"\b(?:overall accuracy|OA|accuracy)\b[^.%\d]{0,30}?(\d+(?:\.\d+)?)\s*%",
                     re.IGNORECASE)
H = Decimal(100)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def matrix(t: Any) -> tuple[list[int], list[int], list[list[Decimal]]] | None:
    """(row indices, column indices, k×k counts) when row labels match column labels."""
    cols = [_norm(str(c)) for c in t.columns]
    rows, cidx = [], []
    for i, r in enumerate(t.rows):
        key = _norm(r.key)
        if key and key in cols[1:]:
            rows.append(i)
            cidx.append(cols.index(key, 1))
    if len(rows) < 2 or len(set(cidx)) != len(cidx):
        return None
    m: list[list[Decimal]] = []
    for i in rows:
        line = []
        for j in cidx:
            c = t.rows[i].cells[j] if j < len(t.rows[i].cells) else None
            if c is None or c.value is None or c.status != "ok" or c.value < 0:
                return None
            line.append(c.value)
        m.append(line)
    return rows, cidx, m


def _counts(m: list[list[Decimal]]) -> bool:
    """Integer counts, not a normalised matrix."""
    if any(v != v.to_integral_value() for line in m for v in line):
        return False
    sums = [sum(line) for line in m]
    csums = [sum(col) for col in zip(*m, strict=True)]
    norm = all(s in (H, Decimal(1)) for s in sums) or all(s in (H, Decimal(1)) for s in csums)
    return not norm and sum(sums) > 0


def _scaled(iv: Interval, value: Decimal) -> Decimal:
    return value * H if iv[1] > Decimal("1.5") else value


@register
class RecomputeConfusion:
    """Accuracy / recall / precision that the printed confusion matrix does not give."""

    id = "recompute.confusion.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "accuracy, recall and precision recomputed from a printed confusion matrix"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or not CONFUSION.search(t.caption or ""):
                continue
            got = matrix(t)
            if got is None or not _counts(got[2]):
                continue
            rows, cidx, m = got
            k = len(m)
            diag = [m[i][i] for i in range(k)]
            rsum = [sum(line) for line in m]
            csum = [sum(m[i][j] for i in range(k)) for j in range(k)]
            checks: list[tuple[str, Any, Any, list[Decimal]]] = []
            cols = [str(c) for c in t.columns]
            for j, col in enumerate(cols):
                rx = RECALL if RECALL.search(col) else PRECISION if PRECISION.search(col) else None
                if rx is None or j in cidx:
                    continue
                for n, i in enumerate(rows):
                    c = t.rows[i].cells[j] if j < len(t.rows[i].cells) else None
                    alts = [diag[n] / s for s in (rsum[n], csum[n]) if s > 0]
                    checks.append((f"{col} of {t.rows[i].key!r}", t.rows[i], c, alts))
            for i, r in enumerate(t.rows):
                if i in rows:
                    continue
                rx = RECALL if RECALL.search(r.key or "") else (
                    PRECISION if PRECISION.search(r.key or "") else None)
                if rx is None:
                    continue
                for n, j in enumerate(cidx):
                    c = r.cells[j] if j < len(r.cells) else None
                    alts = [diag[n] / s for s in (csum[n], rsum[n]) if s > 0]
                    checks.append((f"{r.key} of {cols[j]!r}", r, c, alts))
            total = Decimal(sum(rsum, Decimal(0)))
            acc = Decimal(sum(diag, Decimal(0))) / total
            for mo in OVERALL.finditer(t.caption or ""):
                v = Decimal(mo.group(1))
                dec = len(mo.group(1).split(".")[1]) if "." in mo.group(1) else 0
                half = Decimal(5) * Decimal(10) ** (-dec - 1)
                tested += 1
                d = gap((v - half, v + half), (acc * H, acc * H))
                if d > 0:
                    findings.append(self._finding(ctx, t, None, None, f"overall accuracy "
                                                  f"{mo.group(1)} % in the caption", [acc * H]))
            for where, row, cell, alts in checks:
                iv = cell_interval(cell)
                if iv is None or not alts:
                    continue
                tested += 1
                if all(gap(iv, (_scaled(iv, a), _scaled(iv, a))) > 0 for a in alts):
                    findings.append(self._finding(ctx, t, row, cell, f"{where} printed "
                                                  f"{cell.raw}", [_scaled(iv, a) for a in alts]))
        return make_run(self, ctx.doc_id, tested, findings,
                        "confusion-matrix tables of counts with printed accuracy, recall or "
                        "precision")

    def _finding(self, ctx: DetectorContext, t: Any, row: Any, cell: Any, what: str,
                 want: list[Decimal]) -> Any:
        from ...models import Anchor

        anchors = ([cell_anchor(ctx.doc_id, t, row, cell)] if cell is not None else
                   [Anchor(doc_id=ctx.doc_id, page=t.pages[0], locator=f"{t.id} caption",
                           verbatim=(t.caption or "")[:300])])
        return new_finding(
            ctx.doc_id, self.id, category=Category.numeric_inconsistency,
            severity=Severity.minor, anchors=anchors,
            observed=(f"{t.id}: {what}, but the matrix's counts give "
                      + " or ".join(f"{float(w):.4g}" for w in want)),
            expected="scores computed from the confusion matrix printed beside them",
            benign_explanations_tried=["rounding of the printed score",
                                       "true classes in rows or in columns"],
            missing=["is the score from another run, fold or test set than the matrix?"],
            extra={"recomputed": [str(w) for w in want]})
