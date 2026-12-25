"""recompute.f1_dice — F1 from precision and recall, Dice from IoU (DOM-03).

Two identities hold for any single confusion matrix:

* F1 = 2·P·R / (P + R)
* Dice = 2·IoU / (1 + IoU)

A row (or, with the metrics as row labels, a column) that prints P, R and F1, or IoU and Dice,
is recomputed. Both formulas increase in each argument, so the recomputed interval comes from
the corners of the printed precision intervals and rounding cannot trigger a hit. Values are
fractions when all of them are ≤ 1, percentages otherwise.

Averages do not obey these identities (the mean of per-class F1 is not the F1 of the mean
precision and recall), so summary rows and tables whose header or caption says macro, micro,
weighted, average or mean are skipped and not counted as tested.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from ...extract.table_values import SUMMARY_KEY
from ...models import Category, DetectorRun, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import Interval, cell_anchor, cell_interval, gap, make_run, new_finding

P = re.compile(r"^\s*(P|Prec\.?|Precision|PPV)\b(?!\s*@)", re.IGNORECASE)
R = re.compile(r"^\s*(R|Rec\.?|Recall|Sensitivity|TPR)\b(?!\s*@)", re.IGNORECASE)
F = re.compile(r"^\s*(F1|F-?1|F-?score|F-?measure|F1-?score)\b", re.IGNORECASE)
IOU = re.compile(r"^\s*(IoU|Jaccard)\b", re.IGNORECASE)
DICE = re.compile(r"^\s*(Dice|DSC)\b", re.IGNORECASE)
AVERAGED = re.compile(r"\b(macro|micro|weighted|average[ds]?|mean|avg)\b", re.IGNORECASE)
ONE, TWO, H = Decimal(1), Decimal(2), Decimal(100)


def _f1(p: Decimal, r: Decimal) -> Decimal:
    return TWO * p * r / (p + r) if p + r > 0 else Decimal(0)


def _one(labels: list[str], rx: re.Pattern[str]) -> int | None:
    hits = [i for i, s in enumerate(labels) if rx.search(s)]
    return hits[0] if len(hits) == 1 else None


def _jobs(t: Any) -> list[tuple[str, list[tuple[Any, Any]], str]]:
    """(kind, [(row, cell)…] in formula order, where) for every applicable row or column."""
    out: list[tuple[str, list[tuple[Any, Any]], str]] = []
    cols = [str(c) for c in t.columns]
    ip, ir, i_f = _one(cols, P), _one(cols, R), _one(cols, F)
    ij, i_d = _one(cols, IOU), _one(cols, DICE)
    for r in t.rows:
        if SUMMARY_KEY.search(r.key or "") or AVERAGED.search(r.key or ""):
            continue
        cell = (lambda j, row=r: row.cells[j] if j is not None and 0 < j < len(row.cells)
                else None)
        if None not in (ip, ir, i_f):
            out.append(("f1", [(r, cell(ip)), (r, cell(ir)), (r, cell(i_f))], repr(r.key)))
        if None not in (ij, i_d):
            out.append(("dice", [(r, cell(ij)), (r, cell(i_d))], repr(r.key)))
    keys = [r.key or "" for r in t.rows]
    rp, rr, rf = _one(keys, P), _one(keys, R), _one(keys, F)
    rj, rd = _one(keys, IOU), _one(keys, DICE)
    for j, col in enumerate(cols[1:], start=1):
        if AVERAGED.search(col):
            continue

        def at(i: int | None, j: int = j) -> tuple[Any, Any]:
            row = t.rows[i] if i is not None else None
            return (row, row.cells[j] if row is not None and j < len(row.cells) else None)

        if None not in (rp, rr, rf):
            out.append(("f1", [at(rp), at(rr), at(rf)], repr(col)))
        if None not in (rj, rd):
            out.append(("dice", [at(rj), at(rd)], repr(col)))
    return out


@register
class RecomputeF1Dice:
    """F1 that is not 2PR/(P+R) of its own row; Dice that is not 2J/(1+J)."""

    id = "recompute.f1_dice.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "F1 = 2PR/(P+R) and Dice = 2J/(1+J), within printed precision"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or AVERAGED.search(t.caption or ""):
                continue
            for kind, rc, where in _jobs(t):
                ivs = [cell_interval(c) for _, c in rc]
                if any(iv is None for iv in ivs):
                    continue
                good: list[Interval] = [iv for iv in ivs if iv is not None]
                scale = ONE if all(iv[1] <= ONE for iv in good) else H
                if any(iv[0] < 0 or iv[1] > scale * Decimal("1.0001") for iv in good):
                    continue
                tested += 1
                if kind == "f1":
                    (pl, ph), (rl, rh), shown_iv = good
                    lo, hi = _f1(pl, rl), _f1(ph, rh)
                    formula = "2·P·R/(P+R)"
                else:
                    (jl, jh), shown_iv = good
                    lo = TWO * jl * scale / (scale + jl)   # same units as IoU
                    hi = TWO * jh * scale / (scale + jh)
                    formula = "2·IoU/(1+IoU)"
                d = gap((lo, hi), shown_iv)
                if d <= 0:
                    continue
                cells = [c for _, c in rc]
                findings.append(new_finding(
                    ctx.doc_id, self.id, category=Category.numeric_inconsistency,
                    severity=Severity.minor,
                    anchors=[cell_anchor(ctx.doc_id, t, row, c) for row, c in rc],
                    observed=(f"{t.id}, {where}: printed {cells[-1].raw}, but {formula} of "
                              f"{', '.join(c.raw for c in cells[:-1])} gives "
                              f"{_fmt(lo)}–{_fmt(hi)}"),
                    expected=f"{'F1' if kind == 'f1' else 'Dice'} = {formula} for one "
                             "confusion matrix",
                    benign_explanations_tried=["rounding of every printed value",
                                               "averaged scores (skipped when labelled)"],
                    missing=[("is this score averaged over classes or images without saying "
                             "so?")],
                    extra={"kind": kind, "gap": str(d)}))
        return make_run(self, ctx.doc_id, tested, findings,
                        "rows or columns with P, R and F1, or IoU and Dice (not averaged)")


def _fmt(x: Decimal) -> str:
    return f"{float(x):.4g}"
