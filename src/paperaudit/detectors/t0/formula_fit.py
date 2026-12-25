"""pattern.formula_fit — "measured" values that lie exactly on a low-order polynomial (intent G).

Real measurements scatter. A column sampled along a monotone axis column (≥ 6 points, values
with ≥ 3 significant digits that are not all round) whose least-squares line or parabola
passes through the printed display interval of every point (rounding can explain every
residual) looks computed rather than measured. Reported as a minor candidate: a column that
is theoretical, nominal, designed or fitted is the benign reading, and a header saying so
(theory, nominal, set, design, calculated, fit, model, predicted, simulated) makes it info.
So does a column derived from its axis column: a Δ/difference/ratio/normalised header, or a
line of slope ±1 (value = axis − constant).

Not counted as tested: tables without a monotone non-index axis column, columns with too few
usable cells, and constant columns.
"""

from __future__ import annotations

import itertools
import re
from typing import Any

from ...models import Category, DetectorRun, IntentTag, Severity, Status, Tier
from ..base import DetectorContext, register
from ..tablekit import cell_anchor, cell_interval, make_run, new_finding

# a column derived from its neighbour (a difference, a ratio, a normalised value) lies on a
# line in it by construction
DERIVED = re.compile(r"[Δ∆]|\b(delta|diff\.?|difference|changes?|increases?|decreases?|"
                     r"relative|ratios?|normali[sz]ed|gains?|improv\w*|overhead|reduc\w*|"
                     r"speed-?ups?)\b", re.IGNORECASE)
MIN_POINTS = 6
COMPUTED = re.compile(r"theor|nominal|\bset\b|setting|design|calc|fit|model|predict|simul|"
                      r"ideal|expected|target|reference", re.IGNORECASE)


def _num(t: Any, c: int) -> list[tuple[Any, Any]]:
    out = []
    for r in t.rows:
        if c < len(r.cells):
            cell = r.cells[c]
            if cell.status == "ok" and cell.value is not None and cell_interval(cell):
                out.append((r, cell))
    return out


def _monotone(v: list[float]) -> bool:
    d = [b - a for a, b in itertools.pairwise(v)]
    return bool(d) and (all(x > 0 for x in d) or all(x < 0 for x in d))


def _sig(raw: str) -> int:
    return len(re.sub(r"\D", "", raw.split("e")[0].split("E")[0]).strip("0"))


def exact_poly(xs: list[float], ivs: list[tuple[float, float]]) -> int | None:
    """Lowest degree (1 or 2) whose least-squares fit passes through every display interval."""
    import numpy as np

    x = np.array(xs)
    y = np.array([(lo + hi) / 2 for lo, hi in ivs])
    for deg in (1, 2):
        if len(xs) < MIN_POINTS + deg - 1:
            continue
        coef = np.polyfit(x, y, deg)
        pred = np.polyval(coef, x)
        tol = 1e-9 * max(1.0, float(np.max(np.abs(y))))
        if all(lo - tol <= p <= hi + tol for p, (lo, hi) in zip(pred, ivs, strict=True)):
            return deg
    return None


@register
class PatternFormulaFit:
    id = "pattern.formula_fit.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "Measured columns that lie exactly on a line or parabola of the axis column"

    def applicable(self, ctx: DetectorContext) -> bool:
        return any(t.status == "ok" for t in ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or len(t.rows) < MIN_POINTS:
                continue
            for c in range(2, len(t.columns)):
                vals = _num(t, c)
                if len(vals) < MIN_POINTS:
                    continue
                axis = None
                for a in range(c - 1, 0, -1):          # nearest monotone column to the left
                    ax = {id(r): float(cell.value) for r, cell in _num(t, a)}
                    pts = [(ax[id(r)], cell) for r, cell in vals if id(r) in ax]
                    xs = [p[0] for p in pts]
                    index_like = all(v == int(v) for v in xs) and \
                        [int(v) for v in xs] == list(range(int(xs[0]), int(xs[0]) + len(xs))) \
                        if xs else True
                    if len(pts) == len(vals) and _monotone(xs) and not index_like:
                        axis = (a, pts)
                        break
                if axis is None:
                    continue
                a, pts = axis
                raws = [cell.raw for _, cell in pts]
                ys = [float(cell.value) for _, cell in pts]
                if len(set(ys)) < 3 or sum(_sig(r) >= 3 for r in raws) < len(raws) - 1:
                    continue
                tested += 1
                ivs: list[tuple[float, float]] = []
                for _, cell in pts:
                    iv = cell_interval(cell)
                    if iv is not None:
                        ivs.append((float(iv[0]), float(iv[1])))
                if len(ivs) != len(pts):
                    continue
                deg = exact_poly([p[0] for p in pts], ivs)
                if deg is None:
                    continue
                header = str(t.columns[c])
                xs_ = [p[0] for p in pts]
                mx, my = sum(xs_) / len(xs_), sum(ys) / len(ys)
                sxx = sum((x - mx) ** 2 for x in xs_)
                slope = sum((x - mx) * (y - my) for x, y in zip(xs_, ys, strict=True)) / sxx \
                    if sxx else 0.0
                offset = deg == 1 and abs(abs(slope) - 1) < 0.01     # y = ±x + c: a difference
                computed = bool(COMPUTED.search(header) or COMPUTED.search(t.caption or "")
                                or DERIVED.search(header) or offset)
                r0 = vals[0][0]
                findings.append(new_finding(
                    ctx.doc_id, self.id, category=Category.statistical_anomaly,
                    status=Status.explained_benign if computed else Status.candidate,
                    severity=Severity.info if computed else Severity.minor,
                    intent_tags=[] if computed else [IntentTag.G],
                    anchors=[cell_anchor(ctx.doc_id, t, r0, vals[0][1])],
                    observed=(f"{t.id}, column {header!r}: all {len(pts)} values lie on a "
                              f"{'line' if deg == 1 else 'parabola'} in {t.columns[a]!r} "
                              "within their printed rounding"),
                    expected="measured values scatter around a trend by more than rounding",
                    benign_explanations_tried=(
                        [("the header or caption says the column is computed/nominal, or it is "
                          "a difference/ratio of its axis column (slope ±1 or a Δ/ratio header)")]
                        if computed else ["rounding of every printed value"]),
                    missing=["is the column measured, or computed from a model/design?",
                             "raw measurement data"],
                    extra={"column": header, "axis": t.columns[a], "degree": deg},
                ))
        return make_run(self, ctx.doc_id, tested, findings,
                        "columns of ≥6 values (≥3 significant digits) against a monotone "
                        "non-index axis column")
