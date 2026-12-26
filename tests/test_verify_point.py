"""verify_point (EXT-09): a curve point is checked against the rendered page."""
from __future__ import annotations

import pytest

pytest.importorskip("cv2")
matplotlib = pytest.importorskip("matplotlib")
matplotlib.use("pdf")

import matplotlib.pyplot as plt
import numpy as np

from paperaudit.extract.curves import curves_in_region
from paperaudit.extract.pdf import PdfDocument
from paperaudit.extract.verify import verify_point


def test_drawn_points_agree_blank_area_disagrees(tmp_path):
    fig, ax = plt.subplots(figsize=(4, 3))
    xs = np.arange(6.0)
    ax.plot(xs, 2 * xs + 1, "-o")
    fig.savefig(tmp_path / "f.pdf")
    plt.close(fig)
    with PdfDocument(tmp_path / "f.pdf") as doc:
        w, h = doc.page_size(1)
        fc = curves_in_region(doc, 1, (0, 0, w, h), "Fig. 1", use_ocr=False)
    line = next(c for c in fc.curves if c.kind == "line")
    for x, y in line.pts_pdf[::2]:
        assert verify_point(tmp_path / "f.pdf", 1, x, y).verdict == "agree"
    # a point well away from the line, inside the axes
    _, y0 = line.pts_pdf[0]
    x5, _ = line.pts_pdf[-1]
    assert verify_point(tmp_path / "f.pdf", 1, x5 - 5, y0 - 5).verdict == "disagree"
    assert verify_point(tmp_path / "f.pdf", 1, -50, -50).verdict == "unreadable"
