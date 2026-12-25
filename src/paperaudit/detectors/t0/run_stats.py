"""domain.run_statistics — summaries of repeated runs that cannot all be true (DOM-04), and
domain.tdev_mdev — time deviation against modified Allan deviation (DOM-01).

Run statistics. Benchmark tables report, per method and problem, the best, mean (or median),
worst and standard deviation over repeated runs. Whatever the optimisation direction:

* the mean and the median lie between the best and the worst;
* the standard deviation is not negative;
* a zero standard deviation means best = mean = worst, and best = worst means a zero
  standard deviation.

Average ranks (Friedman). A row named "average rank", "mean rank" or "Friedman rank" that ranks
all k methods of a table has values in [1, k] summing to k(k+1)/2.

Every comparison is made on the printed precision intervals; nothing is reported that rounding
could explain.

TDEV and MDEV. By definition TDEV(τ) = τ · MDEV(τ) / √3. A table with τ, MDEV and TDEV
columns is checked row by row. Units differ between papers (TDEV in s, ns or ps; τ in s or
ms), so the ratio TDEV / (τ·MDEV/√3) only has to be the same power of ten on every row (within
2 % plus rounding); a row whose ratio is off is reported.
"""

from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Any

from ...extract.numparse import parse_number
from ...models import Category, DetectorRun, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import Interval, cell_anchor, cell_interval, make_run, new_finding

STAT = {
    "best": re.compile(r"\b(best|min(?:imum)?)\b", re.IGNORECASE),
    "worst": re.compile(r"\b(worst|max(?:imum)?)\b", re.IGNORECASE),
    "mean": re.compile(r"\b(mean|avg\.?|average|ave\.?)\b", re.IGNORECASE),
    "median": re.compile(r"\b(median|med\.?)\b", re.IGNORECASE),
    "std": re.compile(r"\b(std\.?|s\.?d\.?|standard deviation|stdev)\b", re.IGNORECASE),
}
RANK_ROW = re.compile(r"\b(average|mean|friedman)\b.{0,12}\brank", re.IGNORECASE)


def _stat(label: str) -> str | None:
    hits = [k for k, rx in STAT.items() if rx.search(label)]
    if len(hits) != 1:
        return None
    if hits[0] == "mean" and RANK_ROW.search(label):
        return None
    return hits[0]


def _groups_in_row(t: Any, r: Any) -> list[dict[str, tuple[Any, Interval]]]:
    """Stat columns of one row, split into runs that each start again with a repeated stat
    (Best, Mean, Std, Best, Mean, Std → two methods)."""
    out: list[dict[str, tuple[Any, Interval]]] = []
    cur: dict[str, tuple[Any, Interval]] = {}
    for col, c in zip(t.columns[1:], r.cells[1:], strict=False):
        k = _stat(str(col))
        if k is None:
            continue
        if k in cur:
            out.append(cur)
            cur = {}
        iv = cell_interval(c)
        if iv is not None:
            cur[k] = (c, iv)
    if cur:
        out.append(cur)
    return out


def _groups_in_columns(t: Any) -> list[tuple[Any, dict[str, tuple[Any, Any, Interval]]]]:
    """Rows labelled by statistic ('F1 Best', 'Mean', …): consecutive rows form one problem;
    a repeated statistic starts the next one. Returned per column."""
    blocks: list[list[tuple[str, Any]]] = []
    cur: list[tuple[str, Any]] = []
    for r in t.rows:
        k = _stat(r.key or "")
        if k is None:
            if cur:
                blocks.append(cur)
            cur = []
            continue
        if any(k == kk for kk, _ in cur):
            blocks.append(cur)
            cur = []
        cur.append((k, r))
    if cur:
        blocks.append(cur)
    out = []
    for b in blocks:
        if len(b) < 3:
            continue
        for j, col in enumerate(t.columns[1:], start=1):
            g: dict[str, tuple[Any, Any, Interval]] = {}
            for k, r in b:
                if j < len(r.cells):
                    iv = cell_interval(r.cells[j])
                    if iv is not None:
                        g[k] = (r, r.cells[j], iv)
            out.append((col, g))
    return out


def _problems(g: dict[str, Interval]) -> list[str]:
    out = []
    if "best" in g and "worst" in g:
        lo = min(g["best"][0], g["worst"][0])
        hi = max(g["best"][1], g["worst"][1])
        for k in ("mean", "median"):
            if k in g and (g[k][1] < lo or g[k][0] > hi):
                out.append(f"the {k} lies outside the range from best to worst")
        same = g["best"][0] <= g["worst"][1] and g["worst"][0] <= g["best"][1]
        if "std" in g and same and g["std"][0] > 0 and not _equal_spread(g):
            out.append("best and worst are equal but the standard deviation is not zero")
        if "std" in g and not same and _zero_std_impossible(g):
            out.append("the standard deviation is printed as zero but best and worst differ "
                       f"by more than {MAX_RUNS} runs could hide")
    if "std" in g and g["std"][1] < 0:
        out.append("the standard deviation is negative")
    return out


MAX_RUNS = 1000


def _zero_std_impossible(g: dict[str, Interval]) -> bool:
    """n runs spanning a range R have a standard deviation of at least R/√(2n). A printed 0
    (upper bound = half a unit) contradicts a gap between best and worst that would need more
    than ``MAX_RUNS`` runs."""
    if g["std"][0] > 0:
        return False
    rng = max(g["best"][0], g["worst"][0]) - min(g["best"][1], g["worst"][1])
    return rng > 0 and g["std"][1] < rng / Decimal(2 * MAX_RUNS).sqrt()


def _equal_spread(g: dict[str, Interval]) -> bool:
    """Best and worst can share a display interval while still differing by up to its width;
    a standard deviation no larger than that width is then possible."""
    width = max(g["best"][1] - g["best"][0], g["worst"][1] - g["worst"][0])
    return g["std"][0] <= width


@register
class RunStatistics:
    """Best/mean/worst/std of repeated runs that contradict each other; average-rank rows that
    do not sum to k(k+1)/2."""

    id = "domain.run_statistics.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "Best ≤ mean ≤ worst, std ≥ 0 and zero-spread consistency; Friedman rank sums"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok":
                continue
            for r in t.rows:
                for grp in _groups_in_row(t, r):
                    if len(grp) < 3 or not {"best", "worst"} <= set(grp):
                        continue
                    tested += 1
                    probs = _problems({k: v[1] for k, v in grp.items()})
                    if probs:
                        findings.append(self._finding(ctx, t, [(r, c) for c, _ in grp.values()],
                                                      probs, r.key))
            for col, g in _groups_in_columns(t):
                if len(g) < 3 or not {"best", "worst"} <= set(g):
                    continue
                tested += 1
                probs = _problems({k: v[2] for k, v in g.items()})
                if probs:
                    findings.append(self._finding(ctx, t, [(r, c) for r, c, _ in g.values()],
                                                  probs, str(col)))
            for r in t.rows:
                if not RANK_ROW.search(r.key or ""):
                    continue
                ivs = [cell_interval(c) for c in r.cells[1:]]
                if len(ivs) < 3 or any(iv is None for iv in ivs) or \
                        len(ivs) != len(t.columns) - 1:
                    continue
                tested += 1
                k = len(ivs)
                lo = sum((iv[0] for iv in ivs if iv), Decimal(0))
                hi = sum((iv[1] for iv in ivs if iv), Decimal(0))
                target = Decimal(k * (k + 1)) / 2
                out_of_range = [c for c, iv in zip(r.cells[1:], ivs, strict=True)
                                if iv and (iv[1] < 1 or iv[0] > k)]
                if not (lo <= target <= hi) or out_of_range:
                    why = []
                    if not (lo <= target <= hi):
                        why.append(f"the {k} average ranks sum to {lo:.4g}–{hi:.4g} after "
                                   f"rounding, not {target}")
                    if out_of_range:
                        why.append(f"{len(out_of_range)} rank(s) outside 1…{k}")
                    findings.append(new_finding(
                        ctx.doc_id, self.id, category=Category.numeric_inconsistency,
                        severity=Severity.minor,
                        anchors=[cell_anchor(ctx.doc_id, t, r, c) for c in r.cells[1:4]],
                        observed=f"{t.id}, row {r.key!r}: " + "; ".join(why),
                        expected=f"average ranks of {k} methods lie in [1, {k}] and sum to "
                                 f"{k}(k+1)/2 = {target}",
                        benign_explanations_tried=[("rounding of every rank to its printed "
                                                    "precision")],
                        missing=["are all ranked methods shown in this row?"],
                        extra={"k": k}))
        return make_run(self, ctx.doc_id, tested, findings,
                        "groups of ≥3 of best/mean/median/worst/std; average-rank rows")

    def _finding(self, ctx: DetectorContext, t: Any, cells: list[tuple[Any, Any]],
                 probs: list[str], where: str) -> Any:
        return new_finding(
            ctx.doc_id, self.id, category=Category.numeric_inconsistency,
            severity=Severity.major if any("outside" in p or "negative" in p for p in probs)
            else Severity.minor,
            anchors=[cell_anchor(ctx.doc_id, t, r, c) for r, c in cells],
            observed=f"{t.id}, {where!r}: " + "; ".join(probs) + " ("
            + ", ".join(c.raw for _, c in cells) + ")",
            expected="mean/median between best and worst; std ≥ 0; zero std exactly when "
                     "best = worst",
            benign_explanations_tried=["either optimisation direction",
                                       "rounding to the printed precision"],
            missing=["the per-run results"], extra={"problems": probs})


# ── DOM-01: TDEV = τ · MDEV / √3 ──

# "t (s)": τ often comes out as a plain t when the font has no Greek glyph; only next to MDEV
# and TDEV columns is it taken as the averaging time
TAU = re.compile(r"^\s*(τ|tau|averaging time|integration time|gate time|t(?=\s*[(\[]\s*[mµμ]?s\b))",
                 re.IGNORECASE)
MDEV = re.compile(r"\b(MDEV|MADEV|mod(?:ified)?\.? ?(?:Allan|ADEV|σ))\b", re.IGNORECASE)
TDEV = re.compile(r"\b(TDEV|time deviation|σ_?x)\b", re.IGNORECASE)
TOL = 0.02
SQRT3 = math.sqrt(3)


def _col(t: Any, rx: re.Pattern[str]) -> int | None:
    hits = [j for j, c in enumerate(t.columns) if rx.search(str(c))]
    return hits[0] if len(hits) == 1 else None


@register
class TdevMdev:
    """Rows where the printed TDEV is not τ·MDEV/√3 in the same units as the other rows."""

    id = "domain.tdev_mdev.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "TDEV = τ·MDEV/√3, row by row, up to one power of ten for units"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok":
                continue
            jt = 0 if TAU.search(str(t.columns[0])) else _col(t, TAU)
            jm, jd = _col(t, MDEV), _col(t, TDEV)
            if jt is None or jm is None or jd is None or len({jt, jm, jd}) < 3:
                continue
            ratios = []
            for r in t.rows:
                cells = [r.cells[j] if j < len(r.cells) else None for j in (jt, jm, jd)]
                ivs = [cell_interval(c) for c in cells]
                if jt == 0:            # τ as the row label
                    pn = parse_number(r.key or "")
                    ivs[0] = pn.interval() if pn.value is not None and pn.qualifier is None \
                        else None
                good = [iv for iv in ivs if iv is not None and iv[0] > 0]
                if len(good) < 3:
                    continue
                # τ is a chosen setting, not a measurement: "1 s" means exactly 1 s, not 0.5–1.5
                mid = (good[0][0] + good[0][1]) / 2
                good[0] = (mid, mid)
                (tl, th), (ml, mh), (dl, dh) = [(float(a), float(b)) for a, b in good]
                pred_lo, pred_hi = tl * ml / SQRT3, th * mh / SQRT3
                ratios.append((r, cells, dl / pred_hi, dh / pred_lo))
            if len(ratios) < 3:
                continue
            tested += len(ratios)
            scale = _scale(ratios)
            if scale is None:      # no single unit factor fits most rows: not tested
                tested -= len(ratios)
                continue
            for r, cells, lo, hi in ratios:
                if lo / scale > 1 + TOL or hi / scale < 1 - TOL:
                    mid = math.sqrt(lo * hi) / scale
                    findings.append(new_finding(
                        ctx.doc_id, self.id, category=Category.numeric_inconsistency,
                        severity=Severity.minor,
                        anchors=[cell_anchor(ctx.doc_id, t, r, c) for c in cells if c],
                        observed=(f"{t.id}, row {r.key!r}: TDEV is {mid:.3g} × τ·MDEV/√3 "
                                  f"(other rows: 1 × after a unit factor of {scale:g})"),
                        expected="TDEV(τ) = τ·MDEV(τ)/√3 on every row",
                        benign_explanations_tried=["a common unit factor (s, ms, ns, ps)",
                                                   "rounding of all three values"],
                        missing=["which of the three values is mistyped?"],
                        extra={"scale": scale}))
        return make_run(self, ctx.doc_id, tested, findings, "tables with τ, MDEV and TDEV "
                        "columns")


def _scale(ratios: list[tuple[Any, Any, float, float]]) -> float | None:
    """The power of ten that most rows agree on (at least ⅔ of them), else None."""
    votes: dict[int, int] = {}
    for *_, lo, hi in ratios:
        for e in range(-15, 16):
            s = 10.0 ** e
            if lo / s <= 1 + TOL and hi / s >= 1 - TOL:
                votes[e] = votes.get(e, 0) + 1
    if not votes:
        return None
    e, n = max(votes.items(), key=lambda kv: kv[1])
    return 10.0 ** e if n >= max(3, math.ceil(2 * len(ratios) / 3)) else None
