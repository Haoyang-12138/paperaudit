"""Raster plot digitisation and partial curve matching, on synthetic plots."""

from __future__ import annotations

import math
import random
import shutil

import pytest

from paperaudit.detectors.t0.dup_curves import partial_match
from paperaudit.extract.curves import Curve

TAUS = [1, 2, 4, 10, 20, 40, 100, 200, 400, 1000, 2000, 4000, 10000]


def adev(scale: float, seed: int) -> list[float]:
    rng = random.Random(seed)
    return [scale * t ** -0.75 * math.exp(rng.gauss(0, 0.08)) for t in TAUS]


def curve(cid: str, ys: list[float], dec_per_px: float = 0.003) -> Curve:
    pts = list(zip(TAUS, ys, strict=True))
    return Curve(id=cid, figure=cid.split("/")[0], page=1, panel=0, kind="markers", style={},
                 pts_pdf=[(0.0, 0.0)] * len(pts), points=pts, x_scale="log", y_scale="log",
                 x_res=0.003, y_res=ys[0] * math.log(10) * dec_per_px)


def test_partial_copy_is_found_with_a_calibration_offset():
    a = adev(1e-13, 1)
    b = adev(1e-13, 2)
    for i in (2, 5, 6, 7, 9):                  # five points copied, digitised slightly off
        b[i] = a[i] * 10 ** (0.0025 + random.Random(i).uniform(-0.001, 0.001))
    pm = partial_match(curve("Fig. 1/a", a), curve("Fig. 1/b", b))
    assert pm is not None and pm["matched"] == 5 and abs(abs(pm["offset"]) - 0.0025) < 0.002


def test_whole_copy_and_independent_curves():
    a = adev(1e-13, 3)
    whole = [y * 10 ** random.Random(k).uniform(-0.004, 0.004) for k, y in enumerate(a)]
    pm = partial_match(curve("Fig. 1/a", a), curve("Fig. 2/a", whole))
    assert pm is not None and pm["matched"] >= 12
    assert partial_match(curve("Fig. 1/a", a), curve("Fig. 1/c", adev(1e-13, 4))) is None


def test_converging_curves_are_not_a_partial_copy():
    a = [1e-13 * t ** -0.75 for t in TAUS]
    b = [y * (1 + 0.5 / (1 + t / 50)) for y, t in zip(a, TAUS, strict=True)]   # meets a
    assert partial_match(curve("Fig. 1/a", a), curve("Fig. 1/b", b)) is None


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract binary not installed")
def test_digitise_log_log_markers():
    pytest.importorskip("cv2")
    pytest.importorskip("pytesseract")
    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    from paperaudit.extract.raster_curves import digitize

    series = {"tab:blue": adev(3e-14, 5), "tab:red": adev(1e-13, 6)}
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), dpi=200)
    for ax in axes:
        for color, ys in series.items():
            ax.loglog(TAUS, ys, "-o", color=color, markersize=7, linewidth=1.5)
        ax.set_xlim(1, 1e4)
        ax.set_ylim(1e-17, 1e-12)
        ax.tick_params(direction="in", which="both", labelsize=13)
        ax.set_xlabel("Averaging time (s)")
    fig.tight_layout()
    fig.canvas.draw()
    rgb = np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    plt.close(fig)
    boxes, curves, _notes = digitize(rgb, "Fig. 9", 1)
    assert len(boxes) == 2 and all(b.x_axis.scale == b.y_axis.scale == "log" for b in boxes)
    got = [c for c in curves if c.points and c.panel == 0]
    assert len(got) == 2
    for c in got:
        truth = min(series.values(), key=lambda ys: abs(math.log10(ys[3] / c.points[3][1])))
        assert len(c.points) >= 11
        for x, y in c.points:
            k = min(range(len(TAUS)), key=lambda i: abs(math.log10(TAUS[i] / x)))
            assert abs(math.log10(y / truth[k])) < 0.02


def test_thousands_separator_tick_labels(tmp_path):
    if shutil.which("tesseract") is None:
        pytest.skip("tesseract not installed")
    pytest.importorskip("cv2")
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import StrMethodFormatter
    from PIL import Image

    from paperaudit.extract.raster_curves import digitize

    x = np.linspace(0, 8, 9)
    fig, ax = plt.subplots(figsize=(4, 3), dpi=200)
    ax.plot(x, 1000 + 400 * x, "o")
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    fig.savefig(tmp_path / "r.png")
    plt.close(fig)
    boxes, curves, _ = digitize(np.asarray(Image.open(tmp_path / "r.png").convert("RGB")),
                                "Fig. 1", 1)
    assert boxes and boxes[0].y_axis.scale == "linear"
    pts = next(c for c in curves if c.kind == "markers").points
    assert pts and abs(pts[0][1] - 1000) < 15 and abs(pts[-1][1] - 4200) < 40


def _render(plot, tmp_path):
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from PIL import Image

    fig, ax = plt.subplots(figsize=(4, 3), dpi=200)
    plot(ax)
    fig.savefig(tmp_path / "r.png")
    plt.close(fig)
    return np.asarray(Image.open(tmp_path / "r.png").convert("RGB"))


def test_hollow_markers_and_line_only_series(tmp_path):
    if shutil.which("tesseract") is None:
        pytest.skip("tesseract not installed")
    pytest.importorskip("cv2")
    import numpy as np

    from paperaudit.extract.raster_curves import digitize

    x = np.linspace(0, 8, 9)
    xs = np.linspace(0, 8, 200)

    def plot(ax):
        ax.plot(x, 2 * x + 1, "o", mfc="none", mec="tab:blue", markersize=9, mew=1.5)
        ax.plot(xs, 10 + 0.5 * xs ** 1.5, "-", color="tab:red", linewidth=1.5)

    _, curves, _ = digitize(_render(plot, tmp_path), "Fig. 1", 1)
    hollow = [c for c in curves if c.kind == "markers" and c.points]
    lines = [c for c in curves if c.kind == "line" and c.points]
    assert len(hollow) == 1 and len(hollow[0].points) == 9
    for (vx, vy), ex in zip(sorted(hollow[0].points), x, strict=True):
        assert abs(vx - ex) < 0.15 and abs(vy - (2 * ex + 1)) < 0.4
    assert len(lines) == 1 and len(lines[0].points) >= 30
    for vx, vy in lines[0].points:
        assert abs(vy - (10 + 0.5 * max(vx, 0) ** 1.5)) < 0.4


def test_trace_line_rejects_two_branches():
    np = pytest.importorskip("numpy")
    from paperaudit.extract.raster_curves import _trace_line

    m = np.zeros((200, 300), bool)
    m[50, 10:290] = True
    m[150, 10:290] = True          # two separate branches of one colour
    assert _trace_line(m) == []
    one = np.zeros((200, 300), bool)
    one[100, 10:290] = True
    pts = _trace_line(one)
    assert len(pts) > 50 and all(y == 100 for _, y in pts)


def test_open_axes_without_frame(tmp_path):
    if shutil.which("tesseract") is None:
        pytest.skip("tesseract not installed")
    pytest.importorskip("cv2")
    import numpy as np

    from paperaudit.extract.raster_curves import digitize

    x = np.linspace(0, 8, 9)

    def plot(ax):
        ax.plot(x, 3 * x + 2, "o", color="tab:green", markersize=7)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    boxes, curves, _ = digitize(_render(plot, tmp_path), "Fig. 1", 1)
    assert boxes and boxes[0].x_axis.scale == boxes[0].y_axis.scale == "linear"
    pts = sorted(next(c for c in curves if c.kind == "markers").points)
    assert len(pts) == 9 and abs(pts[0][1] - 2) < 0.4 and abs(pts[-1][1] - 26) < 0.6
