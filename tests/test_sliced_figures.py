"""Figures sliced into thin strips are stitched back and compared like any other image."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from paperaudit.extract.images import composite_array, extract_images, hamming


def _photo(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (12, 14, 3), dtype=np.uint8)
    return Image.fromarray(base).resize((140, 120), Image.BILINEAR)


def _sliced(c: canvas.Canvas, img: Image.Image, x: float, y_top: float, w: float, h: float,
            n: int) -> None:
    """Draw ``img`` as ``n`` horizontal bands, each its own image object."""
    band = img.size[1] // n
    for k in range(n):
        part = img.crop((0, k * band, img.size[0], (k + 1) * band))
        c.drawImage(ImageReader(part), x, y_top - (k + 1) * h / n, width=w, height=h / n)


def test_sliced_photo_matches_its_whole_copy(tmp_path: Path) -> None:
    pdf = tmp_path / "sliced.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 400))
    photo = _photo(7)
    _sliced(c, photo, 40, 360, 140, 120, 60)          # 60 strips of 2 pt
    c.drawImage(ImageReader(photo), 300, 240, width=140, height=120)
    _sliced(c, _photo(8), 40, 200, 140, 120, 60)      # an unrelated sliced photo
    c.save()
    recs = extract_images(pdf)
    strips = [r for r in recs if r.role == "strip"]
    comps = [r for r in recs if r.parts]
    assert len(strips) == 120 and len(comps) == 2
    whole = next(r for r in recs if r.role == "content" and not r.parts)
    first = min(comps, key=lambda r: r.bbox[1])
    other = max(comps, key=lambda r: r.bbox[1])
    assert hamming(first.phash["identity"], whole.phash["identity"]) <= 6
    assert hamming(other.phash["identity"], whole.phash["identity"]) > 12
    arr = composite_array(pdf, first)
    assert arr is not None and arr.shape[:2] == (120, 140)
    assert "reassembled from 60 strips" in first.notes[0]


def test_unaligned_strips_are_not_joined(tmp_path: Path) -> None:
    pdf = tmp_path / "loose.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 400))
    for k in range(5):     # thin rules scattered over the page, not one figure
        c.drawImage(ImageReader(_photo(k).crop((0, 0, 140, 2))), 40 + 37 * k, 300 - 50 * k,
                    width=140, height=2)
    c.save()
    assert [r for r in extract_images(pdf) if r.parts] == []


def test_joined_colour_bar_is_not_a_figure(tmp_path: Path) -> None:
    pdf = tmp_path / "bar.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 400))
    for _ in range(2):          # two identical colour bars, 3 pt wide, in three pieces
        for k in range(3):
            c.drawImage(ImageReader(_photo(3).crop((0, 40 * k, 4, 40 * (k + 1)))),
                        100 + 200 * _, 300 - 24 * (k + 1), width=3, height=24)
    c.save()
    assert [r for r in extract_images(pdf) if r.parts] == []
