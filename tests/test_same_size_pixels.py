"""Images of one pixel size on a page decode to their own pixels (a grid of sample photos
used to decode as copies of the first one, so different photos looked identical)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from paperaudit.extract.pdf import PdfDocument


def _photo(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 255, (60, 70, 3), dtype=np.uint8))


def _pdf(path: Path, seeds: list[int]) -> None:
    c = canvas.Canvas(str(path), pagesize=(600, 300))
    for i, s in enumerate(seeds):
        c.drawImage(ImageReader(_photo(s)), 40 + 120 * i, 120, width=70, height=60)
    c.save()


def test_same_size_images_decode_to_their_own_pixels(tmp_path: Path) -> None:
    pdf = tmp_path / "grid.pdf"
    _pdf(pdf, [1, 2, 3])
    with PdfDocument(pdf) as doc:
        objs = doc.image_objects(1)
        arrs = [doc.image_array(1, o) for o in objs]
    assert len(arrs) == 3 and all(a is not None for a in arrs)
    for i in range(3):
        expected = np.asarray(_photo(i + 1))
        assert np.array_equal(arrs[i], expected), i


def test_identical_images_still_decode_identically(tmp_path: Path) -> None:
    pdf = tmp_path / "dup.pdf"
    _pdf(pdf, [7, 7])
    with PdfDocument(pdf) as doc:
        a, b = (doc.image_array(1, o) for o in doc.image_objects(1))
    assert a is not None and b is not None and np.array_equal(a, b)


def test_overprinted_image_is_one_placement(tmp_path: Path) -> None:
    # a review copy that draws the page three times, each a few points off
    pdf = tmp_path / "over.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 300))
    img = ImageReader(_photo(5))
    for dx in (0, 2, 4):
        c.drawImage(img, 40 + dx, 120 + dx, width=70, height=60)
    c.drawImage(img, 300, 120, width=70, height=60)     # really placed again elsewhere
    c.save()
    with PdfDocument(pdf) as doc:
        assert len(doc.image_objects(1)) == 2
        assert len(doc.image_objects(1, overprint=True)) == 4


def test_overprinted_image_records_are_not_compared(tmp_path: Path) -> None:
    from paperaudit.extract.images import extract_images, similar_pairs

    pdf = tmp_path / "over2.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 300))
    img = ImageReader(_photo(9))
    for dx in (0, 2, 4):
        c.drawImage(img, 40 + dx, 120 + dx, width=70, height=60)
    c.save()
    recs = extract_images(pdf)
    assert [r.role for r in recs].count("overprint") == 2
    assert similar_pairs(recs) == []


def test_inline_glyphs_and_strips_are_not_figures(tmp_path: Path) -> None:
    from paperaudit.extract.images import extract_images

    pdf = tmp_path / "glyph.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 400))
    glyph = ImageReader(Image.fromarray(np.full((200, 40, 3), 30, dtype=np.uint8)))
    for x in (40, 80):
        c.drawImage(glyph, x, 300, width=5, height=24)        # an inline bracket, twice
    strip = ImageReader(_photo(3).resize((300, 30)))
    c.drawImage(strip, 40, 200, width=100, height=1.2)       # a strip of a sliced figure
    c.drawImage(ImageReader(_photo(5).resize((400, 25))), 40, 150, width=136, height=8.5)
    c.drawImage(ImageReader(_photo(4)), 300, 100, width=140, height=120)
    c.save()
    roles = sorted(r.role for r in extract_images(pdf))
    assert roles == ["content", "glyph", "glyph", "strip", "strip"]


def test_same_image_same_place_on_adjacent_pages_is_one(tmp_path: Path) -> None:
    from paperaudit.extract.images import extract_images

    pdf = tmp_path / "spill.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 400))
    img = ImageReader(_photo(11))
    c.drawImage(img, 100, 100, width=140, height=120)
    c.showPage()
    c.drawImage(img, 100, 100, width=140, height=120)          # spilled copy
    c.drawImage(img, 350, 100, width=140, height=120)          # really reused elsewhere
    for _ in range(4):                                         # a longer document
        c.showPage()
        c.drawString(100, 300, "text")
    c.save()
    roles = [r.role for r in extract_images(pdf)]
    assert roles.count("page_spill") == 1 and roles.count("content") == 2


def _text_pdf(path: Path, offsets: list[tuple[float, float]]) -> None:
    c = canvas.Canvas(str(path), pagesize=(600, 400))
    lines = ["The center fitting error of the generated defect ellipse is small",
             "Small hole and large hole results agree with the nominal values",
             "Table 1 lists the fitted parameters for each type of ellipse"]
    for dx, dy in offsets:
        for i, ln in enumerate(lines):
            c.drawString(40 + dx, 350 - 20 * i + dy, ln)
    c.save()


def test_text_printed_three_times_with_offset_keeps_one_layer(tmp_path: Path) -> None:
    pdf = tmp_path / "triple.pdf"
    _text_pdf(pdf, [(0, 0), (-3, 1.5), (-3, 2.5)])
    with PdfDocument(pdf) as doc:
        text = " ".join(w.text for w in doc.words(1))
    assert "The center fitting error" in text and "The The" not in text


def test_normal_text_is_untouched(tmp_path: Path) -> None:
    pdf = tmp_path / "single.pdf"
    _text_pdf(pdf, [(0, 0)])
    with PdfDocument(pdf) as doc:
        text = " ".join(w.text for w in doc.words(1))
    assert text.startswith("The center fitting error") and "agree with the nominal" in text


def test_repeated_curve_ids_get_suffixes() -> None:
    from types import SimpleNamespace as NS

    from paperaudit.pipeline import _unique_ids

    items = [NS(id="Fig. 3:c0"), NS(id="Fig. 3:c1"), NS(id="Fig. 3:c0"), NS(id="Fig. 3:c0")]
    _unique_ids(items)
    assert [i.id for i in items] == ["Fig. 3:c0", "Fig. 3:c1", "Fig. 3:c0#2", "Fig. 3:c0#3"]


def test_text_redrawn_as_scaled_copy_keeps_one_layer(tmp_path: Path) -> None:
    pdf = tmp_path / "scaled.pdf"
    c = canvas.Canvas(str(pdf), pagesize=(600, 400))
    lines = [f"Row {i}: the fitted short axis is {1.9 + i / 10:.4f} mm for hole {i}"
             for i in range(8)]
    for scale, size in ((1.0, 10), (0.9, 9)):
        c.setFont("Helvetica", size)
        for i, ln in enumerate(lines):
            c.drawString(40 * scale + 20, 380 - 18 * i * scale, ln)
    c.save()
    with PdfDocument(pdf) as doc:
        text = " ".join(w.text for w in doc.words(1))
    assert text.count("Row 3:") == 1
