"""bench realcurves (EVA-01): plants on curves, with synthetic Curve objects."""
from __future__ import annotations

import numpy as np

from paperaudit.eval.realcurves import _found, can_test, plant
from paperaudit.extract.curves import Curve


def curve(cid: str, n: int, kind: str = "line", seed: int = 0) -> Curve:
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 10, n)
    y = np.sin(x) + rng.normal(0, 0.05, n)
    return Curve(id=cid, figure="Fig. 1", page=1, panel=0, kind=kind, style={}, pts_pdf=[(float(i), 100.0 + i) for i in range(n)],
                 points=list(zip(x.tolist(), y.tolist(), strict=True)), x_scale="linear",
                 y_scale="linear", x_res=0.01, y_res=0.005)


def _hit(curves: list[Curve]) -> bool:
    return any("PLANT:" in f.observed for f in _found("D", curves))


def test_plants_are_found_and_clean_pair_is_not() -> None:
    a, other = curve("Fig. 1:p0:c0", 120), curve("Fig. 1:p0:c1", 120, seed=1)
    assert not _found("D", [a, other])
    for kind in ("curve_copy", "curve_scaled", "curve_shifted"):
        assert can_test(a, kind)
        assert _hit([other, a, plant(a, kind)]), kind


def test_testability_by_kind() -> None:
    short, markers = curve("s", 8), curve("m", 120, kind="markers")
    assert can_test(short, "curve_copy") and not can_test(short, "curve_scaled")
    assert not can_test(markers, "curve_shifted") and can_test(markers, "curve_scaled")


def test_smooth_curve_cannot_be_tested_for_rescaling() -> None:
    smooth = curve("s", 120)
    smooth.points = [(x, 2 * x + 1) for x, _ in smooth.points]
    assert not can_test(smooth, "curve_scaled") and can_test(smooth, "curve_copy")
