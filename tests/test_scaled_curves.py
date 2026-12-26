"""dup.curves_intra: rescaled copies of noisy curves (synthetic)."""
from __future__ import annotations

from types import SimpleNamespace as NS

import numpy as np

from paperaudit.detectors import DetectorContext, execute
from paperaudit.detectors.t0.dup_curves import DupCurvesIntra, scaled_copy


def curve(cid: str, fig: str, xs: np.ndarray, ys: np.ndarray, res: float = 0.01) -> NS:
    pts = [(float(x), float(y)) for x, y in zip(xs, ys, strict=True)]
    return NS(id=cid, figure=fig, panel=0, kind="line", status="ok", points=pts,
              pts_pdf=[(10 + x, 10 + y) for x, y in pts], page=1, x_scale="linear",
              y_scale="linear", x_res=0.01, y_res=res, label=None, style={})


X = np.linspace(0, 10, 40)
NOISE = np.random.default_rng(3).normal(0, 0.3, 40)


def test_noisy_curve_rescaled_is_found() -> None:
    a = curve("Fig. 2a:c0", "Fig. 2", X, 5 + 0.2 * X + NOISE)
    b = curve("Fig. 5b:c0", "Fig. 5", X, 2.5 * (5 + 0.2 * X + NOISE) + 1.0)
    assert scaled_copy(a, b) is not None
    run = execute(DupCurvesIntra(), DetectorContext(doc_id="D", curves=[a, b],
                                                     available={"curves"}))
    assert any("× " in f.observed and "noise included" in f.observed for f in run.findings)


def test_smooth_proportional_and_independent_noisy_curves_are_not() -> None:
    a = curve("Fig. 2a:c0", "Fig. 2", X, np.sin(X / 3))
    b = curve("Fig. 5b:c0", "Fig. 5", X, 3 * np.sin(X / 3))
    assert scaled_copy(a, b) is None                  # smooth: may be a physical relation
    other = np.random.default_rng(9).normal(0, 0.3, 40)
    c = curve("Fig. 2a:c1", "Fig. 2", X, 5 + 0.2 * X + NOISE)
    d = curve("Fig. 6:c0", "Fig. 6", X, 2.5 * (5 + 0.2 * X + other) + 1.0)
    assert scaled_copy(c, d) is None                  # different noise


def test_flat_curve_is_not_a_scaled_copy_of_anything() -> None:
    a = curve("Fig. 6:r0:c1", "Fig. 6", X, 5 + 0.2 * X + NOISE)
    flat = curve("Fig. 6:r1:c2", "Fig. 6", X, 1.0 + 1e-4 * (5 + 0.2 * X + NOISE))
    assert scaled_copy(a, flat) is None       # a reference line at 1: flat at its resolution
