"""Image objects: decoded-pixel hashes, perceptual hashes and roles (task EXT-08).

* ``pixel_sha256`` hashes the decoded pixels (mode, size, bytes), so the same image placed twice
  matches regardless of how it is scaled on the page.
* ``phash`` is a 64-bit DCT perceptual hash (computed with numpy, no extra dependency), stored
  for all eight orientations so that mirrored or rotated reuse can be found later (DET-09).
* ``role``: ``logo`` (repeated across pages, or small in the page margins), ``decorative`` (tiny),
  or ``content``. ``hint`` (``photo_like`` / ``chart_like`` / ``unknown``) is a weak heuristic
  kept for triage only; the raw features are stored alongside it.

Vector graphics are not images and do not appear here (see EXT-07).
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .captions import Located
from .pdf import BBox

ORIENTATIONS = ("identity", "rot90", "rot180", "rot270", "flip_h", "flip_v", "transpose",
                "transverse")
MARGIN_BAND = 0.10
LOGO_MAX_AREA = 0.03          # of the page area
TINY_PX = 16
GLYPH_PT = 18.0               # placed narrower than this and small in area: a typeset glyph
GLYPH_AREA_PT2 = 600.0        # (inline maths set as images: brackets, matrix entries)
STRIP_PT = 3.0                # placed thinner than this: a strip of a sliced figure
STRIP_ASPECT = 8.0            # or thin (< 12 pt) and this elongated: a slice of a figure
REPEAT_PAGE_FRACTION = 0.5


@dataclass
class ImageRecord:
    page: int
    index: int
    bbox: BBox                                  # points, top-left origin
    px_width: int
    px_height: int
    pixel_sha256: str
    phash: dict[str, int]                       # orientation → 64-bit hash
    role: str = "content"
    hint: str = "unknown"
    features: dict[str, float] = field(default_factory=dict)
    figure_id: str | None = None
    notes: list[str] = field(default_factory=list)
    parts: list[int] = field(default_factory=list)   # strip indices of a reassembled figure

    @property
    def id(self) -> str:
        return f"p{self.page}-img{self.index}"


@dataclass(frozen=True)
class ImagePair:
    a: str
    b: str
    distance: int
    orientation: str
    exact: bool


def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)[:, None]
    x = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * x + 1) * k / (2 * n))
    m[0] *= 1 / np.sqrt(2)
    return m * np.sqrt(2 / n)


_DCT32 = _dct_matrix(32)


def phash(img: Any) -> int:
    """64-bit perceptual hash of a PIL image (DCT of a 32×32 greyscale copy, top-left 8×8)."""
    from PIL import Image

    g = np.asarray(img.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=float)
    low = (_DCT32 @ g @ _DCT32.T)[:8, :8]
    bits = (low > np.median(low)).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def oriented(img: Any) -> dict[str, Any]:
    from PIL import Image

    t = Image.Transpose
    return {
        "identity": img,
        "rot90": img.transpose(t.ROTATE_90),
        "rot180": img.transpose(t.ROTATE_180),
        "rot270": img.transpose(t.ROTATE_270),
        "flip_h": img.transpose(t.FLIP_LEFT_RIGHT),
        "flip_v": img.transpose(t.FLIP_TOP_BOTTOM),
        "transpose": img.transpose(t.TRANSPOSE),
        "transverse": img.transpose(t.TRANSVERSE),
    }


OVERPRINT_BITS = 6   # perceptual-hash distance for a re-encoded over-print copy


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def pixel_digest(img: Any) -> str:
    rgb = img.convert("RGB")
    h = hashlib.sha256(f"{rgb.size[0]}x{rgb.size[1]}".encode())
    h.update(rgb.tobytes())
    return h.hexdigest()


def features(img: Any) -> dict[str, float]:
    small = np.asarray(img.convert("RGB").resize((64, 64)), dtype=np.int32)
    quant = (small // 32).reshape(-1, 3)
    unique = len({tuple(p) for p in quant.tolist()})
    white = float(np.mean(np.all(small > 235, axis=2)))
    return {"unique_colors": float(unique), "white_fraction": white}


def _hint(f: dict[str, float]) -> str:
    if f["white_fraction"] >= 0.5:
        return "chart_like"
    if f["unique_colors"] >= 48:
        return "photo_like"
    return "unknown"


ABUT_PT = 1.5          # strips closer than this (or overlapping by less) touch
ALIGN_PT = 2.0         # and share both edges of the other axis within this
MIN_PARTS = 3
COMPOSITE_BASE = 10000
COMPOSITE_MIN_PT = 20.0


def _runs(strips: list[ImageRecord]) -> list[list[ImageRecord]]:
    """Chains of strips that tile one rectangle: horizontal bands stacked top to bottom, or
    vertical bands side by side, each touching the next and aligned on the other axis."""
    out: list[list[ImageRecord]] = []
    for axis in (1, 0):                      # 1: stacked bands (y), 0: side-by-side (x)
        other = 1 - axis
        rest = sorted(strips, key=lambda r: r.bbox[axis])
        used: set[int] = set()
        for i, r in enumerate(rest):
            if i in used:
                continue
            chain, last = [r], r
            for j in range(i + 1, len(rest)):
                q = rest[j]
                if j in used:
                    continue
                touch = abs(q.bbox[axis] - last.bbox[axis + 2]) <= ABUT_PT
                aligned = (abs(q.bbox[other] - last.bbox[other]) <= ALIGN_PT
                           and abs(q.bbox[other + 2] - last.bbox[other + 2]) <= ALIGN_PT)
                if touch and aligned:
                    chain.append(q)
                    used.add(j)
                    last = q
            if len(chain) >= MIN_PARTS:
                used.add(i)
                out.append(chain)
        strips = [r for r in strips if not any(r is c for ch in out for c in ch)]
    return out


def _stitch(objs: list[Any], parts: list[int], axis: int) -> Any:
    """Paste the strips' native bitmaps edge to edge (axis 1: stacked, 0: side by side)."""
    import pypdfium2 as pdfium
    from PIL import Image

    bitmaps = []
    for i in parts:
        try:
            bitmaps.append(objs[i].get_bitmap(render=False).to_pil().convert("RGB"))
        except (pdfium.PdfiumError, OSError, ValueError, IndexError):
            return None
    if axis == 1:
        w = max(b.size[0] for b in bitmaps)
        bitmaps = [b if b.size[0] == w else b.resize((w, max(1, round(b.size[1] * w / b.size[0]))))
                   for b in bitmaps]
        img = Image.new("RGB", (w, sum(b.size[1] for b in bitmaps)))
        y = 0
        for b in bitmaps:
            img.paste(b, (0, y))
            y += b.size[1]
        return img
    h = max(b.size[1] for b in bitmaps)
    bitmaps = [b if b.size[1] == h else b.resize((max(1, round(b.size[0] * h / b.size[1])), h))
               for b in bitmaps]
    img = Image.new("RGB", (sum(b.size[0] for b in bitmaps), h))
    x = 0
    for b in bitmaps:
        img.paste(b, (x, 0))
        x += b.size[0]
    return img


def composite_array(pdf_path: str | Path, rec: ImageRecord) -> Any:
    """RGB pixels (numpy uint8) of a reassembled figure, stitched again from its strips."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    if not rec.parts:
        return None
    axis = 1 if any("stacked" in n for n in rec.notes) else 0
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        objs = list(doc[rec.page - 1].get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)))
        img = _stitch(objs, rec.parts, axis)
    finally:
        doc.close()
    return None if img is None else np.asarray(img)


def _reassemble(pdf_path: str | Path, records: list[ImageRecord]) -> list[ImageRecord]:
    """Figures sliced into strips (some producers emit a photo as dozens of 1-pt bands) are
    stitched back from the strips' own pixels, so the figure can be hashed and compared like
    any other image. The strips keep their role; the composite gets ``parts``."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    by_page: dict[int, list[ImageRecord]] = defaultdict(list)
    for r in records:
        if r.role == "strip" and r.pixel_sha256:
            by_page[r.page].append(r)
    if not by_page:
        return []
    out: list[ImageRecord] = []
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        for pno, strips in sorted(by_page.items()):
            objs = list(doc[pno - 1].get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,)))
            k = 0
            for chain in _runs(strips):
                axis = 1 if chain[0].bbox[3] <= chain[1].bbox[1] + ABUT_PT else 0
                bbox = (min(r.bbox[0] for r in chain), min(r.bbox[1] for r in chain),
                        max(r.bbox[2] for r in chain), max(r.bbox[3] for r in chain))
                if min(bbox[2] - bbox[0], bbox[3] - bbox[1]) < COMPOSITE_MIN_PT:
                    continue    # still a thin band once joined: a colour bar or a rule
                img = _stitch(objs, [r.index for r in chain], axis)
                if img is None:
                    continue

                rec = ImageRecord(page=pno, index=COMPOSITE_BASE + k, bbox=bbox,
                                  px_width=img.size[0], px_height=img.size[1],
                                  pixel_sha256=pixel_digest(img),
                                  phash={o: phash(v) for o, v in oriented(img).items()},
                                  features=features(img), parts=[r.index for r in chain])
                rec.hint = _hint(rec.features)
                rec.notes.append(f"reassembled from {len(chain)} strips "
                                 f"({'stacked' if axis == 1 else 'side by side'})")
                out.append(rec)
                k += 1
    finally:
        doc.close()
    return out


def _slot(bbox: BBox, tol: float = 5.0) -> tuple[int, int, int, int]:
    """Position bucket used to recognise an image placed at the same spot on many pages."""
    x0, y0, x1, y1 = bbox
    return (round(x0 / tol), round(y0 / tol), round(x1 / tol), round(y1 / tol))


def extract_images(pdf_path: str | Path, located: list[Located] | None = None) -> list[ImageRecord]:
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    records: list[ImageRecord] = []
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        n_pages = len(doc)
        for pno in range(1, n_pages + 1):
            page = doc[pno - 1]
            width, height = page.get_size()
            objs = page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,))
            for idx, obj in enumerate(objs):
                left, bottom, right, top = obj.get_bounds()
                bbox = (float(left), float(height - top), float(right), float(height - bottom))
                try:
                    pil = obj.get_bitmap(render=False).to_pil()
                except (pdfium.PdfiumError, OSError, ValueError) as exc:
                    records.append(ImageRecord(page=pno, index=idx, bbox=bbox, px_width=0,
                                               px_height=0, pixel_sha256="", phash={},
                                               role="undecodable", notes=[repr(exc)]))
                    continue
                rec = ImageRecord(
                    page=pno, index=idx, bbox=bbox, px_width=pil.size[0], px_height=pil.size[1],
                    pixel_sha256=pixel_digest(pil),
                    phash={k: phash(v) for k, v in oriented(pil).items()},
                    features=features(pil),
                )
                rec.hint = _hint(rec.features)
                area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) / (width * height)
                in_margin = bbox[3] < MARGIN_BAND * height or bbox[1] > (1 - MARGIN_BAND) * height
                pw, ph = bbox[2] - bbox[0], bbox[3] - bbox[1]
                thin = min(pw, ph) < STRIP_PT or (min(pw, ph) < 12 and
                                                  max(pw, ph) >= STRIP_ASPECT * min(pw, ph))
                if thin and max(pw, ph) >= 20 and max(rec.px_width, rec.px_height) >= TINY_PX:
                    # a band of a sliced figure is few pixels thick but long: tested before the
                    # tiny rule, else the bands are dropped as decoration and never reassembled
                    rec.role = "strip"
                    rec.notes.append("a thin strip of a sliced figure; compared once "
                                     "reassembled with its neighbours")
                elif min(rec.px_width, rec.px_height) < TINY_PX:
                    rec.role = "decorative"
                elif thin:
                    rec.role = "strip"
                    rec.notes.append("a thin strip of a sliced figure; strips are not compared")
                elif min(pw, ph) < GLYPH_PT and pw * ph < GLYPH_AREA_PT2:
                    rec.role = "glyph"
                    rec.notes.append("a small inline image (typeset maths or a symbol), not a "
                                     "figure")
                elif in_margin and area < LOGO_MAX_AREA:
                    rec.role = "logo"
                records.append(rec)
    finally:
        doc.close()

    records.extend(_reassemble(pdf_path, records))

    # An over-printed page (a review copy drawn two or three times, a few points apart) repeats
    # each image at almost the same place: one placement, not a reuse.
    from .pdf import OVERPRINT_PT

    for i, r in enumerate(records):
        if not r.pixel_sha256 or r.role != "content":
            continue
        for q in records[:i]:
            if q.page != r.page or q.role == "overprint" or not q.pixel_sha256:
                continue
            close = max(abs(a - b) for a, b in zip(q.bbox, r.bbox, strict=True)) <= OVERPRINT_PT
            # the copies may be re-encoded at another pixel size: same place, same picture
            same = q.pixel_sha256 == r.pixel_sha256 or (
                "identity" in q.phash and "identity" in r.phash
                and hamming(q.phash["identity"], r.phash["identity"]) <= OVERPRINT_BITS)
            if close and same:
                r.role = "overprint"
                r.notes.append(f"the same image drawn again over image {q.index} "
                               "(over-printed page)")
                break

    # Some producers also place (clipped, invisible) copies of a neighbouring page's images at
    # the same position: identical pixels at the same place on adjacent pages are one image.
    for i, r in enumerate(records):
        if not r.pixel_sha256 or r.role != "content":
            continue
        for q in records[:i]:
            if q.pixel_sha256 == r.pixel_sha256 and abs(q.page - r.page) == 1 \
                    and q.role == "content" \
                    and max(abs(a - b) for a, b in zip(q.bbox, r.bbox, strict=True)) <= OVERPRINT_PT:
                r.role = "page_spill"
                r.notes.append(f"identical to image {q.index} of page {q.page} at the same "
                               "position (a copy placed on the neighbouring page)")
                break

    # A logo repeats the same pixels at the same place on most pages. The same pixels at
    # different places or sizes are a possible figure reuse and must stay "content".
    pages_by_slot: dict[tuple[str, tuple[int, int, int, int]], set[int]] = defaultdict(set)
    for r in records:
        if r.pixel_sha256:
            pages_by_slot[(r.pixel_sha256, _slot(r.bbox))].add(r.page)
    need = max(2, REPEAT_PAGE_FRACTION * n_pages)
    for r in records:
        pages = pages_by_slot.get((r.pixel_sha256, _slot(r.bbox)), set())
        if r.pixel_sha256 and len(pages) >= need and r.role == "content":
            r.role = "logo"
            r.notes.append(f"same pixels at the same position on {len(pages)} pages")

    for loc in located or []:
        if loc.kind not in ("figure", "scheme") or loc.region is None:
            continue
        x0, y0, x1, y1 = loc.region
        for r in records:
            cx, cy = (r.bbox[0] + r.bbox[2]) / 2, (r.bbox[1] + r.bbox[3]) / 2
            if r.page == loc.page and x0 <= cx <= x1 and y0 <= cy <= y1:
                r.figure_id = loc.id
    return records


def similar_pairs(records: list[ImageRecord], max_distance: int = 6,
                  roles: tuple[str, ...] = ("content",)) -> list[ImagePair]:
    """Candidate duplicate pairs among images with the given roles.

    ``exact`` pairs share decoded pixels. Otherwise the smallest Hamming distance between the
    first image's hash and any orientation of the second is reported. Candidates only: whether a
    repeat is legitimate (same panel shown twice, cited figure) is decided later (P dimension).
    """
    pool = [r for r in records if r.role in roles and r.phash]
    out = []
    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            if a.pixel_sha256 == b.pixel_sha256:
                out.append(ImagePair(a.id, b.id, 0, "identity", True))
                continue
            dist, orient = min((hamming(a.phash["identity"], h), o) for o, h in b.phash.items())
            if dist <= max_distance:
                out.append(ImagePair(a.id, b.id, dist, orient, False))
    return out
