"""Curve copies planted among the curves extracted from real papers (task EVA-01).

``bench inject`` and ``bench sets`` draw their own plots. This bench takes the user's real PDFs,
extracts their curves with the normal pipeline, and plants one copy in the list of curves (not
in the PDF), in a figure of its own:

* ``curve_copy``   — the same points as a real curve;
* ``curve_scaled`` — the real curve as y' = 2.5·y + 1 (the same data on another axis);
* ``curve_shifted``— the real curve moved along x by a tenth of its span (a re-used trace).

Each plant is compared with its source curve and up to eight other curves of the same paper
(pairwise comparison of every curve of a long paper for every plant would take hours).

A plant the detector cannot test by design is counted as not testable: a rescaled copy of a
curve with under 10 points, of a smooth curve (median second difference within 3 resolution
units: two smooth curves may be truly proportional) or of a flat one; a shifted copy of anything
but a dense line. A real curve is used
only if ``dup.curves`` can test it (calibrated, enough points, nonzero
resolution); a curve it would not test is counted as not testable. The clean variant is the
paper's own curve list: open ``dup.curves`` findings there are listed (they may be real
signals or false positives and are counted, not hidden). Nothing from the PDFs is written to
the repository; the report names papers only by the file stem the user passed in.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

KINDS = ("curve_copy", "curve_scaled", "curve_shifted")
DETECTOR = "dup.curves"
MAX_PER_PAPER = 3
CONTEXT = 8      # other curves of the paper compared alongside each plant


def can_test(c: Any, kind: str) -> bool:
    """Whether dup.curves can test this kind of plant on curve c: rescaled copies need ≥10
    points on linear y axes, not smooth and not flat at the curve's resolution; shifted copies
    need a dense line (≥50 points, linear x)."""
    import numpy as np

    from ..detectors.t0.dup_curves import SCALED_MIN

    n = len(c.points or [])
    if kind == "curve_scaled":
        if n < SCALED_MIN or c.y_scale == "log":
            return False
        ys = np.array([p[1] for p in sorted(c.points or [])])
        res = float(c.y_res or 0)
        # dup.curves skips smooth curves (they may be truly proportional) and flat ones
        return bool(np.median(np.abs(np.diff(ys, 2))) > 3 * res and np.ptp(ys) >= 10 * res)
    if kind == "curve_shifted":
        return c.kind != "markers" and n >= 50 and c.x_scale != "log"
    return True


@dataclass
class Result:
    planted: dict[str, int] = field(default_factory=dict)
    caught: dict[str, int] = field(default_factory=dict)
    not_testable: dict[str, int] = field(default_factory=dict)
    untestable: int = 0
    papers: int = 0
    curves_used: int = 0
    clean: int = 0
    clean_flagged: int = 0
    misses: list[str] = field(default_factory=list)


def _usable(c: Any) -> bool:
    from ..detectors.t0.dup_curves import _usable as usable

    return bool(usable(c))


def plant(c: Any, kind: str) -> Any:
    p = copy.deepcopy(c)
    p.id, p.figure = f"PLANT:{kind}", "Fig. 999"
    pts = list(c.points)
    if kind == "curve_scaled":
        p.points = [(x, 2.5 * y + 1.0) for x, y in pts]
        p.y_res = 2.5 * float(c.y_res)
    elif kind == "curve_shifted":
        xs = [x for x, _ in pts]
        dx = 0.1 * (max(xs) - min(xs))
        p.points = [(x + dx, y) for x, y in pts]
    return p


def _found(doc_id: str, curves: list[Any]) -> list[Any]:
    from ..detectors import all_detectors, execute
    from ..detectors.base import DetectorContext

    ctx = DetectorContext(doc_id=doc_id, curves=curves, available={"curves"})
    out = []
    for k, cls in all_detectors().items():
        if k.startswith(DETECTOR):
            out += [f for f in execute(cls(), ctx).findings if f.status.value == "candidate"]
    return out


def run(pdfs: list[Path], seed: int = 0, progress: bool = False) -> Result:
    from ..extract.captions import locate
    from ..extract.curves import extract_curves
    from ..extract.layout import analyze_document
    from ..extract.pdf import PdfDocument

    rng = random.Random(seed)
    res = Result()
    for pdf in pdfs:
        with PdfDocument(pdf) as doc:
            layout = analyze_document(doc)
            figs = extract_curves(doc, locate(doc, layout))
        curves = [c for fc in figs for c in fc.curves]
        usable = [c for c in curves if _usable(c)]
        if progress:
            import sys

            print(f"{pdf.stem}: {len(curves)} curves, {len(usable)} testable", file=sys.stderr,
                  flush=True)
        res.untestable += len([c for c in curves if c.points and not _usable(c)])
        if not usable:
            continue
        res.papers += 1
        res.clean += 1
        if _found(pdf.stem, usable):
            res.clean_flagged += 1
        for c in rng.sample(usable, min(MAX_PER_PAPER, len(usable))):
            res.curves_used += 1
            others = [o for o in usable if o is not c]
            context = rng.sample(others, min(CONTEXT, len(others)))
            for kind in KINDS:
                if not can_test(c, kind):
                    res.not_testable[kind] = res.not_testable.get(kind, 0) + 1
                    continue
                res.planted[kind] = res.planted.get(kind, 0) + 1
                hit = [f for f in _found(pdf.stem, [*context, c, plant(c, kind)])
                       if "PLANT:" in f.observed or "Fig. 999" in f.observed
                       or any("Fig. 999" in a.locator for a in f.anchors)]
                if hit:
                    res.caught[kind] = res.caught.get(kind, 0) + 1
                else:
                    res.misses.append(f"{pdf.stem} {c.id}: {kind} ({len(c.points or [])} points)")
    return res


def report(res: Result) -> str:
    head = (f"{res.papers} paper(s) with testable curves, {res.curves_used} curve(s) copied "
            f"({res.untestable} extracted curves not testable by {DETECTOR})")
    lines = [head, "", "type           caught / planted"]
    for k in KINDS:
        lines.append(f"{k:<14} {res.caught.get(k, 0):>4} / {res.planted.get(k, 0)}"
                     f"   (not testable on the chosen curve: {res.not_testable.get(k, 0)})")
    lines.append(f"papers whose own curves already give a {DETECTOR} finding: "
                 f"{res.clean_flagged} / {res.clean}")
    if res.misses:
        lines += ["", "misses:"] + [f"  {m}" for m in res.misses[:30]]
    return "\n".join(lines)
