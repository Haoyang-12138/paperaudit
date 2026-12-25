"""Generation signatures (intent tag G).

pattern.sequence — repeated measurements that move in a deterministic saw-tooth.
    Example shape: "independent" repeats whose successive differences repeat a fixed pattern
    such as −a, −b, +(a+b), −a, −b, … . For a run of ≥ 8 repeats of one quantity (rows numbered 1…n in a table, or a
    marker series on x = 1…n), the steps between neighbours are counted in units of the last
    printed digit. Under independent noise with the run's own SD, rounded the same way, it is
    rare to see as many downward steps with as narrow a spread of step sizes. The probability is
    estimated by a seeded Monte-Carlo (20 000 draws); p < 0.001 is reported.
    Not applied to monotone runs or runs that vary by more than 10 % (trends, sweeps).

pattern.sequence (alternation) — the same runs of ≥ 10 numbered repeats: values that switch
    above/below their median more often than any of 20 000 random orderings of the same values
    would (permutation runs test, p < 0.001). Minor: an alternating set-up (two sensors, two
    sweep directions) is the benign reading.

pattern.sequence (endpoints) — the first or last point of a property sampled along a monotone
    axis (a column against the axis column to its left, ≥ 6 points) that sits far off the trend
    of the others: its residual from a line fitted to the remaining points exceeds 8× their
    scatter (and the printed precision) and 15 % of their level. Minor and open: a real change
    at the end of a range (start-up transient, phase change) is the benign reading.

pattern.grid — positions or angles that sit on an exact grid.
    Example shape: "measured" centres that lie exactly on two radii at a fixed angular step,
    or fitted axis vectors whose tilt angles all fall on a 0.001° grid. Checked here:
    (a) tables with x and y columns: all points on ≤ 2 radii and on one angular step, within
        what the printed precision allows; (b) tables with direction cosines (l, m, n): the
        tilt angle arccos(n) on a 0.001° grid. Design (nominal) positions are a benign reading
        and are listed as such.
"""

from __future__ import annotations

import itertools
import math
import re
from decimal import Decimal
from typing import Any

from ...extract.numparse import parse_number
from ...models import Category, DetectorRun, IntentTag, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import cell_anchor, cell_unit, make_run, new_finding

SIMS = 20000
P_SEQ = 1e-3
INDEX_KEY = re.compile(r"^\s*(?:(?:no\.?|run|trial|test|#|meas\w*)\s*)?(\d{1,3})\s*$",
                       re.IGNORECASE)


# ───────────────────────────── saw-tooth ─────────────────────────────

def _steps(values: list[Decimal], unit: Decimal) -> list[int]:
    return [round((b - a) / unit) for a, b in itertools.pairwise(values)]


def _runs(values: list[Decimal]) -> int | None:
    """Runs above/below the median (ties to the median dropped)."""
    srt = sorted(values)
    n = len(srt)
    med = srt[n // 2] if n % 2 else (srt[n // 2 - 1] + srt[n // 2]) / 2
    signs = [v > med for v in values if v != med]
    if len(signs) < 8:
        return None
    return 1 + sum(a != b for a, b in itertools.pairwise(signs))


def alternation_p(values: list[Decimal], seed: int = 0, sims: int = SIMS) -> float | None:
    """Permutation p-value of at least as many runs above/below the median as observed:
    independent repeats in random order alternate this often only by chance. Distribution-free
    (the values themselves are shuffled), so rounding and skew need no model."""
    import random

    obs = _runs(values)
    if obs is None or len(values) < ALT_MIN:
        return None
    rng = random.Random(seed)
    vals = list(values)
    hits = 0
    for _ in range(sims):
        rng.shuffle(vals)
        r = _runs(vals)
        if r is not None and r >= obs:
            hits += 1
    return (hits + 1) / (sims + 1)


ALT_MIN = 10


def sawtooth_p(values: list[Decimal], unit: Decimal, seed: int = 0) -> float | None:
    """Probability, under independent rounded Gaussian noise, of at least as many downward
    steps with a spread of downward step sizes no wider than observed."""
    import numpy as np

    n = len(values)
    steps = _steps(values, unit)
    neg = [s for s in steps if s < 0]
    if n < 8 or len(neg) < 3 or all(s < 0 for s in steps) or all(s > 0 for s in steps):
        return None
    mean = sum(values, Decimal(0)) / n
    sd = float((sum(((v - mean) ** 2 for v in values), Decimal(0)) / (n - 1)).sqrt())
    if sd == 0 or (mean and sd / abs(float(mean)) > 0.1):
        return None
    spread = max(neg) - min(neg)
    rng = np.random.default_rng(seed)
    x = np.round(rng.normal(0.0, sd / float(unit), size=(SIMS, n)))
    d = np.diff(x, axis=1)
    negs = d < 0
    count = negs.sum(axis=1)
    big = np.where(negs, d, -np.inf).max(axis=1)
    small = np.where(negs, d, np.inf).min(axis=1)
    ok = (count >= len(neg)) & ((big - small) <= spread)
    return float((ok.sum() + 1) / (SIMS + 1))


END_K = 8.0          # endpoint residual / scatter of the rest
END_REL = 0.15       # endpoint residual / level of the rest
END_MIN = 6
TOTAL_KEY = re.compile(r"\b(total|sum|overall|average|avg|mean|all)\b", re.IGNORECASE)


def endpoint_outlier(xs: list[float], ys: list[float], half: float, rel: float = END_REL
                     ) -> tuple[int, float, float, float] | None:
    """(index, value, predicted, scatter) for an endpoint far off the line through the rest."""
    import numpy as np

    n = len(xs)
    if n < END_MIN:
        return None
    for i in (0, n - 1):
        rx = np.array([x for j, x in enumerate(xs) if j != i])
        ry = np.array([y for j, y in enumerate(ys) if j != i])
        if np.ptp(rx) == 0:
            return None
        b, a = np.polyfit(rx, ry, 1)
        resid = ry - (a + b * rx)
        scatter = float(np.sqrt((resid ** 2).sum() / (len(rx) - 2)))
        pred = float(a + b * xs[i])
        r = abs(ys[i] - pred)
        level = float(np.median(np.abs(ry)))
        if r > END_K * max(scatter, half) and (rel == 0 or (level and r > rel * level)):
            return i, ys[i], pred, scatter
    return None


def _base(header: str) -> str:
    return re.sub(r"\s*\[\d+\]\s*$", "", str(header)).strip().lower()


def _monotone(vals: list[float]) -> bool:
    d = [b - a for a, b in itertools.pairwise(vals)]
    return bool(d) and (all(x > 0 for x in d) or all(x < 0 for x in d))


@register
class PatternSequence:
    id = "pattern.sequence.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "Saw-tooth regularity in repeated measurements (tables and marker series)"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.tables or ctx.curves)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or len(t.rows) < 8:
                continue
            idx = [INDEX_KEY.match(r.key) for r in t.rows]
            nums = [int(m.group(1)) for m in idx if m]
            if len(nums) < 8 or nums != list(range(nums[0], nums[0] + len(nums))):
                continue
            rows = [r for r, m in zip(t.rows, idx, strict=True) if m]
            for c in range(1, len(t.columns)):
                cells = [r.cells[c] for r in rows if c < len(r.cells)]
                if len(cells) != len(rows) or any(x.status != "ok" or x.value is None
                                                  or x.decimals is None for x in cells):
                    continue
                units = [u for u in (cell_unit(x) for x in cells) if u is not None]
                if len(units) != len(cells):
                    continue
                unit = min(units)
                p = sawtooth_p([x.value for x in cells], unit)
                tested += 1
                alt = alternation_p([x.value for x in cells])
                if alt is not None and alt < P_SEQ and (p is None or p >= P_SEQ):
                    findings.append(new_finding(
                        ctx.doc_id, self.id, category=Category.statistical_anomaly,
                        severity=Severity.minor, intent_tags=[IntentTag.G],
                        anchors=[cell_anchor(ctx.doc_id, t, rows[0], cells[0])],
                        observed=(f"{t.id}, column {t.columns[c]!r}: {len(cells)} repeats "
                                  f"alternate above/below their median {_runs([x.value for x in cells])} "
                                  f"times (permutation p = {alt:.1g})"),
                        expected="independent repeats in measurement order do not alternate "
                                 "regularly around their median",
                        benign_explanations_tried=[("a distribution-free permutation test on "
                                                   "the printed values")],
                        missing=[("the order in which the repeats were measured; an "
                                 "alternating set-up (two sensors, two directions) explains it")],
                        extra={"test": "runs_above_median"}))
                if p is not None and p < P_SEQ:
                    steps = _steps([x.value for x in cells], unit)
                    findings.append(self._finding(ctx, t.id + f", column {t.columns[c]!r}",
                                                  steps, p, [cell_anchor(ctx.doc_id, t, rows[0],
                                                                         cells[0])]))
        for cv in ctx.curves:
            if cv.status != "ok" or not cv.points or cv.kind != "markers" or \
                    len(cv.points) < 8:
                continue
            xs = [round(x, 6) for x, _ in cv.points]
            gaps = {round(b - a, 3) for a, b in itertools.pairwise(xs)}
            if len(gaps) != 1:
                continue
            res = cv.y_res or 0.0
            unit = Decimal(str(max(res, 1e-12))).normalize()
            values = [Decimal(str(y)) for _, y in cv.points]
            p = sawtooth_p(values, unit)
            tested += 1
            if p is not None and p < P_SEQ:
                xs_pdf = [q[0] for q in cv.pts_pdf]
                ys_pdf = [q[1] for q in cv.pts_pdf]
                from ...models import Anchor
                findings.append(self._finding(ctx, cv.id, _steps(values, unit), p, [Anchor(
                    doc_id=ctx.doc_id, page=cv.page,
                    bbox=(min(xs_pdf), min(ys_pdf), max(xs_pdf), max(ys_pdf)),
                    locator=cv.id, verbatim="")], read_from_figure=True))
        e_tested, e_findings = self._endpoints(ctx)
        return make_run(self, ctx.doc_id, tested + e_tested, findings + e_findings,
                        "runs of ≥8 repeats: table rows numbered 1…n, evenly spaced markers; "
                        "endpoints of ≥6-point columns against a monotone axis column")

    def _endpoints(self, ctx: DetectorContext) -> tuple[int, list[Any]]:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or len(t.rows) < END_MIN:
                continue
            ncol = len(t.columns)

            def col(c: int, t: Any = t) -> list[tuple[Any, Any]]:
                return [(r, r.cells[c]) for r in t.rows if c < len(r.cells)
                        and r.cells[c].status == "ok" and r.cells[c].value is not None]

            for c in range(1, ncol):
                vals = col(c)
                if len(vals) < END_MIN:
                    continue
                axis = None
                for a in range(c - 1, -1, -1):      # nearest monotone column to the left
                    if a:
                        ax = {id(r): float(x.value) for r, x in col(a)}
                    else:        # the row keys themselves (e.g. temperatures)
                        ax = {}
                        for r in t.rows:
                            pk = parse_number(r.key) if r.key else None
                            if pk is not None and pk.status == "ok" and pk.value is not None \
                                    and pk.unit is None:
                                ax[id(r)] = float(pk.value)
                    pts = [(ax[id(r)], float(x.value), x) for r, x in vals if id(r) in ax]
                    axv = [p[0] for p in pts]
                    # rows numbered 1…n are a list, not a sampled axis
                    if len(pts) != len(vals) or not axv:
                        continue
                    index_like = all(v == int(v) for v in axv) and \
                        [int(v) for v in axv] == list(range(int(axv[0]), int(axv[0]) + len(axv)))
                    if len(pts) == len(vals) and _monotone(axv) and not index_like:
                        axis = (a, pts)
                        break
                if axis is None:
                    continue
                a, pts = axis
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                base = _base(t.columns[c])
                if sum(_base(h) == base for h in t.columns) > 1:
                    continue        # a repeated axis column (T, T [2] …): a grid, not a property
                # half a unit in the last printed place, in the value's own units (1.2E-05 →
                # 5E-08), from the coarsest printed value
                exps = [p[2].value.as_tuple().exponent for p in pts]
                half = max(0.5 * 10.0 ** e for e in exps if isinstance(e, int)) if exps else 0.0
                tested += 1
                hit = endpoint_outlier(xs, ys, half)
                if hit is None:
                    continue
                if all(y > 0 for y in ys):
                    # growth that is exponential along the axis (run times, rates) is a straight
                    # line in log space: an endpoint must be off the trend there too
                    lg = endpoint_outlier(xs, [math.log(y) for y in ys], 0.0, rel=0)
                    if lg is None or lg[0] != hit[0]:
                        continue
                    if all(x > 0 for x in xs):
                        # a power law (Allan deviation against τ = 1, 10, 100 …) is straight
                        # in log–log
                        ll = endpoint_outlier([math.log(x) for x in xs],
                                              [math.log(y) for y in ys], 0.0, rel=0)
                        if ll is None or ll[0] != hit[0]:
                            continue
                i, _v, pred, sc = hit
                row, cell = vals[i]
                rest = [y for j, y in enumerate(ys) if j != i]
                if TOTAL_KEY.search(row.key) or abs(ys[i] - sum(rest)) <= 0.01 * abs(ys[i]) or \
                        abs(ys[i] - sum(rest) / len(rest)) <= half:
                    continue        # a total or mean row
                findings.append(new_finding(
                    ctx.doc_id, self.id, category=Category.statistical_anomaly,
                    severity=Severity.minor,
                    anchors=[cell_anchor(ctx.doc_id, t, row, cell)],
                    observed=(f"{t.id}, column {t.columns[c]!r}: the {'first' if i == 0 else 'last'}"
                              f" point {cell.raw} (at {t.columns[a] if a else 'row'} "
                              f"{xs[i]:g}) is off the trend of the other {len(xs) - 1} points "
                              f"(line through them predicts {pred:.4g}; their scatter {sc:.2g})"),
                    expected="a property sampled along an axis follows the trend of its "
                             "neighbours within their scatter",
                    benign_explanations_tried=["printed precision of the column"],
                    missing=[("is there a physical change at the end of the range (start-up "
                              "transient, phase change)?"),
                             "source of this point (measured, cited, extrapolated)?"],
                    extra={"column": t.columns[c], "index": i},
                ))
        return tested, findings

    def _finding(self, ctx: DetectorContext, where: str, steps: list[int], p: float,
                 anchors: list[Any], read_from_figure: bool = False) -> Any:
        return new_finding(
            ctx.doc_id, self.id, category=Category.statistical_anomaly,
            severity=Severity.minor if read_from_figure else Severity.major,
            intent_tags=[IntentTag.G], anchors=anchors,
            observed=f"{where}: successive steps (last-digit units) {steps}",
            expected=f"independent repeats; probability of this regularity p ≈ {p:.1g}",
            benign_explanations_tried=["independent noise with the run's own SD, rounded"],
            missing=["raw measurement log with order and time stamps",
                     "is there a periodic drift (temperature, rotation stage)?"] +
                    (["figure read-out resolution: confirm with the vector data"]
                     if read_from_figure else []),
            extra={"p": p},
        )


# ───────────────────────────── grids ─────────────────────────────

def _col(t: Any, pattern: str) -> int | None:
    for i, c in enumerate(t.columns):
        if i and re.match(pattern, c.split(" / ")[-1].strip(), re.IGNORECASE):
            return i
    return None


def polar_grid(xy: list[tuple[float, float]], unit: float) -> tuple[float, str] | None:
    """(probability-like score, description) if the points lie on ≤2 radii and one angular
    step around some centre, within what rounding of x, y allows. The centre is tried at the
    coordinate origin and at the points' centroid: positions in a measurement frame are rarely
    centred on the part (a symmetric grid's centroid is its centre)."""
    if len(xy) < 8:
        return None
    hit = _polar_grid_at(xy, unit, 0.0, 0.0)
    if hit:
        return hit
    cx, cy = sum(x for x, _ in xy) / len(xy), sum(y for _, y in xy) / len(xy)
    hit = _polar_grid_at([(x - cx, y - cy) for x, y in xy], unit, cx, cy)
    return hit


def _polar_grid_at(xy: list[tuple[float, float]], unit: float, cx: float, cy: float
                   ) -> tuple[float, str] | None:
    r = [math.hypot(x, y) for x, y in xy]
    th = [math.degrees(math.atan2(y, x)) % 360 for x, y in xy]
    tol_r = 2 * unit
    radii: list[float] = []
    for v in sorted(r):
        if not radii or v - radii[-1] > tol_r:
            radii.append(v)
    if len(radii) > 2 or min(r) < 10 * unit:
        return None
    for step in (90.0, 60.0, 45.0, 30.0, 22.5, 15.0):
        offset = th[0] % step
        res = []
        for v, rad in zip(th, r, strict=True):
            d = ((v - offset) / step) - round((v - offset) / step)
            res.append(abs(d * step) / math.degrees(unit / rad))   # in rounding units
        if max(res) <= 2.0:
            centre = "" if (cx, cy) == (0.0, 0.0) else f" around ({cx:.4f}, {cy:.4f})"
            return (0.0, (f"{len(xy)} points on {len(radii)} radius/radii "
                         f"({', '.join(f'{x:.4f}' for x in radii)}){centre} at {offset:.4f}° "
                         f"+ k·{step}°"))
    return None


_L, _M, _N = (re.compile(rf"^\s*{c}\s*\d?\s*$", re.IGNORECASE) for c in "lmn")


def _direction_vectors(t: Any) -> tuple[list[tuple[float, float, float]] | None, int]:
    """Direction vectors (l, m, n) of a table: three columns headed l/m/n (one vector per row),
    or — transposed — rows labelled l, m, n in that order (one vector per value column; the
    label may sit in the row key or the first cell). None when the table has neither."""
    cl, cm, cn = _col(t, r"^l\d?\b"), _col(t, r"^m\d?\b"), _col(t, r"^n\d?\b")
    if cl and cm and cn:
        vecs = []
        for r in t.rows:
            v = [r.cells[k].value if k < len(r.cells) else None for k in (cl, cm, cn)]
            if all(x is not None for x in v):
                vecs.append(tuple(float(x) for x in v if x is not None))
        return vecs, cl          # type: ignore[return-value]

    def label(r: Any) -> str:
        if r.key and any(p.match(r.key) for p in (_L, _M, _N)):
            return str(r.key)
        first = next((c for c in r.cells[1:] if c.status not in ("empty",) and c.raw.strip()),
                     None)
        return first.raw if first is not None and first.value is None else str(r.key or "")

    rows = t.rows
    tvecs: list[tuple[float, float, float]] = []
    for i in range(len(rows) - 2):
        if not (_L.match(label(rows[i])) and _M.match(label(rows[i + 1]))
                and _N.match(label(rows[i + 2]))):
            continue
        trio = rows[i:i + 3]
        width = min(len(r.cells) for r in trio)
        for j in range(1, width):
            v = [r.cells[j].value for r in trio]
            if all(x is not None for x in v):
                tvecs.append((float(v[0]), float(v[1]), float(v[2])))   # type: ignore[arg-type]
    return (tvecs, 1) if tvecs else (None, 0)


CONTROL_RUNS = 20
CONTROL_WEAK = 2


def _shuffled_control(pts: list[tuple[float, float]], unit: float) -> int:
    """Within-paper control: pair each x with the y of another row (a fixed set of
    permutations) and count how often the polar-grid test still passes."""
    import random

    rng = random.Random(0)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    n = 0
    for _ in range(CONTROL_RUNS):
        perm = ys[:]
        rng.shuffle(perm)
        if polar_grid(list(zip(xs, perm, strict=True)), unit):
            n += 1
    return n


@register
class PatternGrid:
    id = "pattern.grid.v1"
    tier = Tier.T0
    requires = frozenset({"tables"})
    description = "Measured positions/angles on an exact grid (polar grid, 0.001° tilt grid)"

    def applicable(self, ctx: DetectorContext) -> bool:
        return any(t.status == "ok" for t in ctx.tables)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        tested, findings = 0, []
        for t in ctx.tables:
            if t.status != "ok" or len(t.rows) < 8:
                continue
            cx, cy = _col(t, r"^x\b"), _col(t, r"^y\b")
            if cx and cy:
                pts, units = [], []
                for r in t.rows:
                    a, b = r.cells[cx], r.cells[cy]
                    if a.value is not None and b.value is not None and a.status == b.status \
                            == "ok":
                        pts.append((float(a.value), float(b.value)))
                        units += [float(u) for u in (cell_unit(a), cell_unit(b))
                                  if u is not None]
                tested += 1
                hit = polar_grid(pts, min(units)) if pts and units else None
                if hit:
                    ctrl = _shuffled_control(pts, min(units))
                    findings.append(self._finding(
                        ctx, t, cx, hit[1] + f"; control: {ctrl} of {CONTROL_RUNS} re-pairings "
                        "of the same x and y values lie on a polar grid", control=ctrl))
            vectors, anchor_col = _direction_vectors(t)
            if vectors is not None:
                tested += 1
                angles, worst = [], 0.0
                for l_, m_, n_ in vectors:
                    norm = math.sqrt(l_ * l_ + m_ * m_ + n_ * n_)
                    if norm == 0:
                        continue          # vectors may be scaled (×1000): only direction counts
                    theta = math.degrees(math.acos(max(-1.0, min(1.0, n_ / norm))))
                    angles.append(theta)
                    worst = max(worst, abs(theta * 1000 - round(theta * 1000)) / 1000)
                if len(angles) >= 8 and worst < 5e-6:
                    p = (2 * worst / 1e-3) ** len(angles)
                    # no re-pairing control here: vectors of similar tilt keep their angle
                    # when components are swapped between rows, so such a control is not null
                    findings.append(self._finding(
                        ctx, t, anchor_col, f"tilt angles arccos(n/|v|) of {len(angles)} "
                        f"vectors all within {worst:.1e}° of a 0.001° grid (chance ≈ {p:.0e} "
                        "for fitted values)"))
        return make_run(self, ctx.doc_id, tested, findings,
                        "tables with x/y columns (≥8 rows) or direction vectors l/m/n as columns "
                        "or as rows (≥8 vectors)")

    def _finding(self, ctx: DetectorContext, t: Any, col: int, what: str,
                 control: int = 0) -> Any:
        r0 = t.rows[0]
        # the same numbers re-combined land on a grid too: the regularity comes from how the
        # values are printed, not from the geometry — reported, but not as a major signal
        weak = control >= CONTROL_WEAK
        return new_finding(
            ctx.doc_id, self.id, category=Category.statistical_anomaly,
            severity=Severity.minor if weak else Severity.major,
            intent_tags=[IntentTag.G], anchors=[cell_anchor(ctx.doc_id, t, r0, r0.cells[col])],
            observed=f"{t.id}: {what}",
            expected="measured or fitted values scatter around nominal positions",
            benign_explanations_tried=[("not excluded: the table may list nominal (design) "
                                       "values rather than measurements"),
                                       ("control: the same values re-paired across rows "
                                        + ("also fall on a grid, so the printing format may "
                                           "explain it" if weak else
                                           "do not fall on a grid, so the regularity is in the "
                                           "geometry of the rows"))],
            missing=["are these measured values? raw images / fit outputs"],
        )
