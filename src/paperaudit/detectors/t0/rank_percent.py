"""recompute.rank_percent — rank and percentage columns recomputed from the table (DET-01).

* **Rank columns** (header "Rank"): the ranks must follow the order of some other numeric
  column of the same table, ascending or descending; tied values may share a rank (minimum or
  average rank). The column and direction are inferred from the data: one must reproduce at
  least two thirds of the rows (and at least 3); rows it does not reproduce are minor.
* **Percentage columns** (header "%" or "Percentage" alone, or naming a share, proportion,
  fraction or contribution; "Accuracy (%)" is a unit and does not count): each row
  must equal another column's value divided by that column's total over the rows, × 100 (or as a
  fraction), within the printed precision. Same inference rule.

No column reproducing enough rows means the formula is unknown: not tested (not a pass).
Summary rows (Total, Average, …) are left out of both.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from ...extract.table_values import SUMMARY_KEY
from ...models import Category, DetectorRun, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import cell_anchor, cell_interval, gap, make_run, new_finding

RANK = re.compile(r"^\s*(rank|ranking|rank\s*\(.*\))\s*$", re.IGNORECASE)
# a share of a total, not merely a value in per cent ("Accuracy (%)" is a unit, not a share)
PERCENT = re.compile(r"^\s*(%|percent(age)?|\(%\))\s*$|\b(share|proportion|fraction|percentage of|"
                     r"contribution)\b|% of\b", re.IGNORECASE)
H = Decimal(100)


def _num_cols(t: Any) -> list[int]:
    out = []
    for j in range(1, len(t.columns)):
        vals = [r.cells[j] for r in t.rows if j < len(r.cells)]
        if sum(cell_interval(c) is not None for c in vals) >= 3:
            out.append(j)
    return out


def _ranks(values: list[Decimal], descending: bool) -> list[tuple[Decimal, Decimal]]:
    """Accepted rank range per value: (minimum rank, average rank) of its tie group."""
    order = sorted(values, reverse=descending)
    out = []
    for v in values:
        first = order.index(v) + 1
        n = order.count(v)
        out.append((Decimal(first), Decimal(first) + Decimal(n - 1) / 2))
    return out


def _adopt(hits: list[bool]) -> bool:
    return len(hits) >= 3 and sum(hits) >= max(3, 2 * len(hits) / 3)


@register
class RankPercent:
    """Rank or percentage columns that no other column of the table reproduces row by row."""

    id = "recompute.rank_percent.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "rank and percentage columns recomputed from another column of the table"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok":
                continue
            rows = [r for r in t.rows if not SUMMARY_KEY.search(r.key or "")]
            nums = _num_cols(t)
            for j, col in enumerate(t.columns):
                if j == 0 or j not in nums:
                    continue
                kind = "rank" if RANK.match(str(col)) else (
                    "percent" if PERCENT.search(str(col)) else None)
                if kind is None:
                    continue
                best: tuple[int, list[tuple[Any, bool, str]]] | None = None
                for k in nums:
                    if k == j:
                        continue
                    for variant in ((True, False) if kind == "rank" else ("100", "1")):
                        got = self._check(rows, j, k, kind, variant)
                        if got is None:
                            continue
                        n_ok = sum(ok for _, ok, _ in got)
                        if _adopt([ok for _, ok, _ in got]) and (best is None or n_ok > best[0]):
                            best = (n_ok, [(c, ok, f"{t.columns[k]!r} {d}") for c, ok, d in got])
                if best is None:
                    continue
                tested += 1
                for (row, cell), ok, why in best[1]:
                    if ok:
                        continue
                    findings.append(new_finding(
                        ctx.doc_id, self.id, category=Category.numeric_inconsistency,
                        severity=Severity.minor, anchors=[cell_anchor(ctx.doc_id, t, row, cell)],
                        observed=(f"{t.id}, row {row.key!r}: {col} printed {cell.raw}, but the "
                                  f"other rows follow {why}, which gives another value here"),
                        expected=f"every row of the {kind} column follows the same rule",
                        benign_explanations_tried=["ties may share a rank (min or average)",
                                                   "rounding of every printed value",
                                                   "summary rows left out"],
                        missing=["is this row ranked or normalised on another basis?"],
                        extra={"kind": kind}))
        return make_run(self, ctx.doc_id, tested, findings,
                        "rank or percentage columns that another column reproduces in ≥2/3 rows")

    @staticmethod
    def _check(rows: list[Any], j: int, k: int, kind: str, variant: Any
               ) -> list[tuple[tuple[Any, Any], bool, str]] | None:
        pairs = []
        for r in rows:
            if max(j, k) >= len(r.cells):
                continue
            a, b = r.cells[j], r.cells[k]
            ia, ib = cell_interval(a), cell_interval(b)
            if ia is None or ib is None or a.value is None or b.value is None:
                continue
            pairs.append((r, a, ia, b, ib))
        if len(pairs) < 3:
            return None
        out = []
        if kind == "rank":
            ranks = _ranks([b.value for *_, b, _ib in pairs], descending=bool(variant))
            for (r, a, ia, _b, _ib), (lo, avg) in zip(pairs, ranks, strict=True):
                ok = a.value in (lo, avg)
                out.append(((r, a), ok, f"ranked {'descending' if variant else 'ascending'}"))
            return out
        total_lo = sum((ib[0] for *_, ib in pairs), Decimal(0))
        total_hi = sum((ib[1] for *_, ib in pairs), Decimal(0))
        if total_lo <= 0:
            return None
        scale = H if variant == "100" else Decimal(1)
        for r, a, ia, _b, ib in pairs:
            lo, hi = ib[0] / total_hi * scale, ib[1] / total_lo * scale
            ok = gap(ia, (lo, hi)) <= 0
            out.append(((r, a), ok, f"as a share of its column total (× {variant})"))
        return out
