"""recompute.change_columns — a column of differences, percentage changes or ratios that its
own row does not give (DET-01).

A column whose header announces a derived quantity (improvement, gain, reduction, change, Δ,
difference, ratio, speed-up) is recomputed from every pair of other numeric columns of the
same table under each candidate formula: B − A, A − B, (B − A)/A·100, (A − B)/A·100,
(B − A)/B·100, (A − B)/B·100, B/A, A/B. The formula the paper uses is not stated, so it is
taken from the data: a formula counts only if it reproduces at least ⅔ of the rows (and ≥ 3)
within the printed precision of all three cells (interval arithmetic: every corner of the
operands' display intervals). The rows that formula does not reproduce are reported; when no
formula reproduces enough rows the column is not counted as tested (the formula is unknown,
which is not a pass).
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable
from decimal import Decimal, DivisionByZero, InvalidOperation
from typing import Any

from ...models import Category, DetectorRun, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import Interval, cell_anchor, cell_interval, gap, make_run, new_finding

# whole words: "ratio" used to match inside "Duration", "diff" inside "different"
CUE = re.compile(r"\b(improv\w*|gains?|reduc\w*|changes?|diff\.?|difference|delta|ratios?|"
                 r"speed-?ups?|savings?|increases?|decreases?|relative)\b|Δ", re.IGNORECASE)
MIN_FIT = 2 / 3
MIN_ROWS = 3

H = Decimal(100)
FORMULAS: dict[str, Callable[[Decimal, Decimal], Decimal]] = {
    "B − A": lambda a, b: b - a,
    "A − B": lambda a, b: a - b,
    "(B − A)/A × 100": lambda a, b: (b - a) / a * H,
    "(A − B)/A × 100": lambda a, b: (a - b) / a * H,
    "(B − A)/B × 100": lambda a, b: (b - a) / b * H,
    "(A − B)/B × 100": lambda a, b: (a - b) / b * H,
    "B / A": lambda a, b: b / a,
    "A / B": lambda a, b: a / b,
}


def _range(name: str, f: Callable[[Decimal, Decimal], Decimal], ia: Interval, ib: Interval
           ) -> Interval | None:
    """Range of f over the corners of the two display intervals (f is monotone in each
    argument away from zero; a denominator interval containing 0 gives no range)."""
    denom = ib if name.endswith("/B × 100") or name == "A / B" else ia
    if "/" in name and denom[0] <= 0 <= denom[1]:
        return None
    try:
        vals = [f(a, b) for a in ia for b in ib]
    except (DivisionByZero, InvalidOperation, ZeroDivisionError):
        return None
    return (min(vals), max(vals))


def _rows(t: Any, a: int, b: int, c: int) -> list[tuple[Any, Interval, Interval, Interval]]:
    out = []
    for r in t.rows:
        if max(a, b, c) >= len(r.cells):
            continue
        ia, ib, ic = (cell_interval(r.cells[j]) for j in (a, b, c))
        if ia is not None and ib is not None and ic is not None:
            out.append((r, ia, ib, ic))
    return out


@register
class RecomputeChangeColumns:
    id = "recompute.change_columns.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = ("Difference / percentage-change / ratio columns recomputed from their row "
                   "(formula inferred from the rows it reproduces)")

    def applicable(self, ctx: DetectorContext) -> bool:
        return any(t.status == "ok" for t in ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or len(t.rows) < MIN_ROWS:
                continue
            ncol = len(t.columns)
            for c in range(1, ncol):
                if not CUE.search(str(t.columns[c])):
                    continue
                best: tuple[int, str, int, int, list[Any]] | None = None
                for a, b in itertools.permutations([j for j in range(1, ncol) if j != c], 2):
                    if a > b:
                        continue        # A/B order is covered by the formulas
                    rows = _rows(t, a, b, c)
                    if len(rows) < MIN_ROWS:
                        continue
                    for name, f in FORMULAS.items():
                        miss = []
                        fit = 0
                        for r, ia, ib, ic in rows:
                            rng = _range(name, f, ia, ib)
                            if rng is None:
                                continue
                            if gap(rng, ic) == 0:
                                fit += 1
                            else:
                                miss.append((r, rng, ic))
                        n = fit + len(miss)
                        if n >= MIN_ROWS and fit >= MIN_ROWS and fit >= MIN_FIT * n and \
                                (best is None or fit > best[0]):
                            best = (fit, name, a, b, miss)
                if best is None:
                    continue
                tested += 1
                fit, name, a, b, miss = best
                for r, rng, _ic in miss:
                    cell = r.cells[c]
                    mid = (rng[0] + rng[1]) / 2
                    findings.append(new_finding(
                        ctx.doc_id, self.id, category=Category.numeric_inconsistency,
                        severity=Severity.minor,
                        anchors=[cell_anchor(ctx.doc_id, t, r, cell),
                                 cell_anchor(ctx.doc_id, t, r, r.cells[a]),
                                 cell_anchor(ctx.doc_id, t, r, r.cells[b])],
                        observed=(f"{t.id}, row {r.key!r}: {t.columns[c]!r} prints {cell.raw}; "
                                  f"A = {t.columns[a]!r} ({r.cells[a].raw}), B = "
                                  f"{t.columns[b]!r} ({r.cells[b].raw}) give {name} = "
                                  f"{mid:.4g} (range {rng[0]:.4g} … {rng[1]:.4g})"),
                        expected=(f"the formula that reproduces {fit} other rows of this column "
                                  "within printed precision also reproduces this row"),
                        benign_explanations_tried=[
                            "printed precision of all three cells",
                            ("all eight difference / % change / ratio formulas over every "
                             "column pair")],
                        missing=[("is this row computed from other (unrounded or unlisted) "
                                  "values?"), "check against the page render"],
                        extra={"formula": name, "columns": [t.columns[a], t.columns[b]],
                               "rows_fit": fit},
                    ))
        return make_run(self, ctx.doc_id, tested, findings,
                        "columns whose header names a difference/change/ratio, with a formula "
                        "reproducing ≥⅔ of their rows")
