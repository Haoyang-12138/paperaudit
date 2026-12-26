from __future__ import annotations

import numpy as np

from paperaudit.analysis.series import compare_external, refit, sensitivity, shift_match


def _walk(seed: int, n: int = 400) -> list[tuple[float, float]]:
    rng = np.random.default_rng(seed)
    y = np.cumsum(rng.normal(0, 1, n)) + 5 * np.sin(np.arange(n) / 40)
    return [(float(i), float(v)) for i, v in enumerate(y)]


def test_shifted_copy_keeps_its_noise():
    a = _walk(1)
    b = [(x - 37.0, y + 3.0) for x, y in a]                 # same data, moved in time and level
    r = shift_match(a, b)
    assert r is not None and abs(r.shift - 37.0) < 2 and min(r.residual_corr.values()) > 0.95
    assert abs(r.controls["shuffled_residual_corr"]) < 0.2
    ind = shift_match(a, _walk(2))
    assert ind is not None and max(ind.residual_corr.values()) < 0.5


def test_refit_and_sensitivity():
    pts = [(float(t), 2e-13 * t ** -0.5) for t in (1, 2, 4, 10, 20, 40, 100)]
    f = refit(pts, "power")
    assert abs(f["params"][1] + 0.5) < 1e-6
    assert all(abs(s["change"]) < 1e-6 for s in sensitivity(pts, "power"))


def test_external_comparison_keeps_both_outcomes():
    curve = [(1.0, 1e-13), (10.0, 3e-14), (100.0, 1e-14)]
    ref = [{"x": 10, "y": 3.1e-14, "source": "S", "quote": "q"},
           {"x": 100, "y": 3e-15, "source": "S", "quote": "q"}]
    v = [r["verdict"] for r in compare_external(curve, ref)]
    assert v == ["consistent", "inconsistent"]


def test_turning_moments_of_shifted_copy_and_independent_noise() -> None:
    import numpy as np

    from paperaudit.analysis.series import shift_match

    rng = np.random.default_rng(3)
    x = np.linspace(0, 10, 400)
    base = np.sin(x)
    noise_a = rng.normal(0, 0.05, 400)
    a = list(zip(x, base + noise_a, strict=True))
    copy = list(zip(x + 1.5, base + noise_a + 0.2, strict=True))   # same noise, shifted
    other = list(zip(x + 1.5, base + rng.normal(0, 0.05, 400), strict=True))
    rc = shift_match(a, copy)
    ro = shift_match(a, other)
    assert rc is not None and ro is not None
    assert rc.controls["turning_points_matched"] > 0.9
    assert rc.controls["turning_points_matched_shuffled"] < 0.5
    assert ro.controls["turning_points_matched"] < 0.5
