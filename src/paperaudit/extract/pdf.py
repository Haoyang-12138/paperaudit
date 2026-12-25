"""PDF loading and deterministic page rendering (task EXT-01).

Conventions used everywhere in paper-audit:

* **Page numbers are 1-based.**
* **Coordinates are PDF points with the origin at the top-left of the page**:
  ``bbox = (x0, top, x1, bottom)``. Convert to pixels of a rendering with :func:`bbox_to_pixels`.
* **Render file names are deterministic**: ``p{page:04d}@{dpi}dpi.png``. Zero-padding is fixed,
  so lexical order equals page order regardless of page count (inconsistent padding once caused
  the wrong page to be read during a manual audit).

Backends: pdfplumber / pdfminer.six (MIT) for text and geometry, pypdfium2 (Apache-2.0/BSD-3) for
rendering. Both are optional dependencies (``pip install paper-audit[pdf]``).
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

BBox = tuple[float, float, float, float]

WORD_GAP_RATIO = 0.15     # gap between characters, as a fraction of font size, that splits words

# Control characters that legitimately appear in extracted text.
_ALLOWED_CONTROL = {"\n", "\t", "\r"}


def _require_backends() -> tuple[Any, Any]:
    try:
        import pdfplumber
        import pypdfium2
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ImportError(
            "PDF support needs the 'pdf' extra: pip install 'paper-audit[pdf]'"
        ) from exc
    return pdfplumber, pypdfium2


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def _on_page(bbox: BBox, width: float, height: float, tol: float = 1.0) -> bool:
    x0, top, x1, bottom = bbox
    return x1 > -tol and x0 < width + tol and bottom > -tol and top < height + tol


def render_name(page: int, dpi: int) -> str:
    if page < 1:
        raise ValueError("pages are 1-based")
    return f"p{page:04d}@{dpi}dpi.png"


def bbox_to_pixels(bbox: BBox, dpi: int) -> tuple[int, int, int, int]:
    """Convert a point-space bbox to pixel coordinates in a rendering at ``dpi``."""
    s = dpi / 72.0
    x0, top, x1, bottom = bbox
    return (round(x0 * s), round(top * s), round(x1 * s), round(bottom * s))


OVERPRINT_PT = 8.0   # same image stream redrawn this close: one placement (over-printed page)
OVERPRINT_TEXT_FRACTION = 0.2   # share of glyphs with a twin at one diagonal offset


def _repeated_layers(pts: list[tuple[str, float, float]]) -> set[tuple[str, float, float]]:
    """A page whose whole text is drawn again as a scaled copy (each layer drawn in turn, so
    the glyph sequence is one text repeated k = 2 or 3 times): the glyphs of every layer
    after the first. Requires the k segments to be ≥ 95 % identical."""
    from difflib import SequenceMatcher

    seq = "".join(t for t, _, _ in pts)
    n = len(seq)
    for k in (3, 2):   # three layers first: two halves of three layers also look alike
        m = n // k
        if m < 50:
            continue
        segs = [seq[i * m:(i + 1) * m] for i in range(k)]
        # cheap test on the openings first: ordinary pages fail here
        if not all(SequenceMatcher(None, segs[0][:300], sg[:300], autojunk=False).ratio() > 0.9
                   for sg in segs[1:]):
            continue
        def box(part: list[tuple[str, float, float]]) -> tuple[float, float, float, float]:
            xs, ys = [x for _, x, _ in part], [y for _, _, y in part]
            return min(xs), min(ys), max(xs), max(ys)

        def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
            w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
            h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
            inter = w * h
            union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
            return inter / union if union > 0 else 0.0

        # a copy covers the same part of the page; text that merely repeats further down
        # (a list, a repeated sentence) does not
        first = box(pts[:m])
        if any(iou(first, box(pts[i * m:(i + 1) * m])) < 0.6 for i in range(1, k)):
            continue
        if all(SequenceMatcher(None, segs[0], sg, autojunk=False).ratio() > 0.95
               for sg in segs[1:]):
            return {(t, round(x, 2), round(y, 2)) for t, x, y in pts[m:]}
    return set()


def overprint_copies(chars: list[dict[str, Any]]) -> set[tuple[str, float, float]]:
    """Glyphs of a text layer printed again with one small diagonal offset (|dx|, |dy| ≤ 7 pt,
    dy ≠ 0, so letters repeated along a line are never taken for copies): the keys
    (text, x0, top) of every copy after the first, or an empty set if the page has none."""
    from collections import Counter

    pts = [(c.get("text") or "", float(c["x0"]), float(c["top"])) for c in chars
           if (c.get("text") or "").strip()]
    if len(pts) < 50:
        return set()
    grid: dict[tuple[str, int, int], list[tuple[float, float]]] = {}
    for t, x, y in pts:
        grid.setdefault((t, int(x // 8), int(y // 8)), []).append((x, y))
    votes: Counter[tuple[float, float]] = Counter()
    for t, x, y in pts:
        gx, gy = int(x // 8), int(y // 8)
        for ix in (gx - 1, gx, gx + 1):
            for iy in (gy - 1, gy, gy + 1):
                for qx, qy in grid.get((t, ix, iy), []):
                    dx, dy = qx - x, qy - y
                    if 0.4 <= abs(dy) <= 7 and abs(dx) <= 7:
                        votes[(round(dx * 2) / 2, round(dy * 2) / 2)] += 1
    offs = [v for v, n in votes.items() if n >= OVERPRINT_TEXT_FRACTION * len(pts)]
    if not offs:
        return _repeated_layers(pts)
    # keep the layer drawn first; a glyph is a copy if a kept glyph sits at one of the offsets
    kept: dict[tuple[str, int, int], list[tuple[float, float]]] = {}
    drop: set[tuple[str, float, float]] = set()
    for t, x, y in pts:
        gx, gy = int(x // 8), int(y // 8)
        twin = False
        for ix in (gx - 1, gx, gx + 1):
            for iy in (gy - 1, gy, gy + 1):
                for kx, ky in kept.get((t, ix, iy), []):
                    if any(abs((x - kx) - dx) <= 0.6 and abs((y - ky) - dy) <= 0.6
                           or abs((kx - x) - dx) <= 0.6 and abs((ky - y) - dy) <= 0.6
                           for dx, dy in offs):
                        twin = True
                        break
        if twin:
            drop.add((t, round(x, 2), round(y, 2)))
        else:
            kept.setdefault((t, gx, gy), []).append((x, y))
    return drop


@dataclass(frozen=True)
class Word:
    text: str
    page: int
    bbox: BBox
    font: str | None = None
    size: float | None = None
    upright: bool = True


@dataclass(frozen=True)
class Char:
    text: str
    page: int
    bbox: BBox
    font: str | None = None
    size: float = 0.0
    upright: bool = True


@dataclass(frozen=True)
class ImageObject:
    page: int
    bbox: BBox
    src_width: int | None
    src_height: int | None
    stream_sha256: str | None
    name: str | None = None


@dataclass(frozen=True)
class Graphic:
    """A vector or raster drawing object: kind is 'line', 'rect', 'curve' or 'image'."""

    kind: str
    page: int
    bbox: BBox


def _color(c: Any) -> Any:
    """Hashable colour: tuples of rounded floats, a rounded gray level, or None."""
    if c is None:
        return None
    if isinstance(c, (list, tuple)):
        try:
            return tuple(round(float(v), 3) for v in c)
        except (TypeError, ValueError):
            return str(c)
    try:
        return round(float(c), 3)
    except (TypeError, ValueError):
        return str(c)


@dataclass
class VectorPath:
    """One painted vector path (line, rect or curve) with its geometry and style.

    ``pts`` are path vertices in page points, origin top-left. ``bezier`` is True if the path has
    curve segments (circles, smooth markers); then ``pts`` holds only the segment end points.
    Colours are as reported by pdfminer: a gray level, an RGB/CMYK tuple, or None.
    """

    kind: str
    page: int
    bbox: BBox
    pts: list[tuple[float, float]]
    stroke: bool
    fill: bool
    stroke_color: Any
    fill_color: Any
    linewidth: float
    dash: Any = None
    bezier: bool = False


@dataclass
class TextQuality:
    """Signals that the text layer may be unreliable (see design.md §4 M2 gates)."""

    page: int
    n_chars: int
    n_control: int = 0
    n_private_use: int = 0
    n_replacement: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def suspicious(self) -> bool:
        return bool(self.notes)


def assess_text(text: str, page: int) -> TextQuality:
    q = TextQuality(page=page, n_chars=len(text))
    for ch in text:
        cat = unicodedata.category(ch)
        if cat == "Cc" and ch not in _ALLOWED_CONTROL:
            q.n_control += 1
        elif cat == "Co":
            q.n_private_use += 1
        elif ch == "�":
            q.n_replacement += 1
    if q.n_control:
        q.notes.append(f"{q.n_control} control characters (symbols may be mis-encoded)")
    if q.n_private_use:
        q.notes.append(f"{q.n_private_use} private-use code points (custom font encoding)")
    if q.n_replacement:
        q.notes.append(f"{q.n_replacement} replacement characters (undecodable glyphs)")
    if q.n_chars == 0:
        q.notes.append("no text layer (scanned page or text converted to outlines)")
    return q


class PdfDocument:
    """Read-only access to one PDF. Use as a context manager."""

    def __init__(self, path: str | Path):
        pdfplumber, _ = _require_backends()
        self.path = Path(path)
        self.sha256 = sha256_file(self.path)
        self._pdf = pdfplumber.open(str(self.path))
        self.n_pages: int = len(self._pdf.pages)
        # words lying entirely outside the visible page (hidden text), per page; filled by words()
        self.offpage_words: dict[int, int] = {}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._pdf.close()

    def _page(self, page: int) -> Any:
        if not 1 <= page <= self.n_pages:
            raise IndexError(f"page {page} out of range 1..{self.n_pages}")
        return self._pdf.pages[page - 1]

    @property
    def metadata(self) -> dict[str, Any]:
        return dict(self._pdf.metadata or {})

    def page_size(self, page: int) -> tuple[float, float]:
        p = self._page(page)
        return (float(p.width), float(p.height))

    def words(self, page: int, dedupe: bool = False) -> list[Word]:
        """Words with bounding boxes in reading order as stored in the PDF (no column repair).

        ``dedupe=True`` drops glyphs drawn twice at the same position before words are built;
        otherwise a duplicate text layer yields words like ``vvaalluuee``. A page whose text is
        printed again with a small diagonal offset (review copies printed two or three times:
        "The The The center center center") keeps only the first layer.
        """
        p = self._page(page)
        if dedupe:
            p = p.dedupe_chars(tolerance=1)
        drop = overprint_copies(p.chars)
        if drop:
            p = p.filter(lambda o: o.get("object_type") != "char" or
                         (o.get("text"), round(float(o["x0"]), 2), round(float(o["top"]), 2))
                         not in drop)
        # Word gaps relative to font size: tightly set PDFs without space characters would
        # otherwise merge whole lines into one "word" with the default 3 pt tolerance.
        raw = p.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False,
                              use_text_flow=False, x_tolerance_ratio=WORD_GAP_RATIO)
        words = [
            Word(text=w["text"], page=page,
                 bbox=(float(w["x0"]), float(w["top"]), float(w["x1"]), float(w["bottom"])),
                 font=w.get("fontname"), size=float(w["size"]) if "size" in w else None,
                 upright=bool(w.get("upright", True)))
            for w in raw
        ]
        visible = [w for w in words if _on_page(w.bbox, float(p.width), float(p.height))]
        self.offpage_words[page] = len(words) - len(visible)
        return visible

    def chars(self, page: int) -> list[Char]:
        p = self._page(page)
        return [
            Char(text=c["text"], page=page,
                 bbox=(float(c["x0"]), float(c["top"]), float(c["x1"]), float(c["bottom"])),
                 font=c.get("fontname"), size=float(c.get("size", 0.0)),
                 upright=bool(c.get("upright", True)))
            for c in p.chars
        ]

    def image_objects(self, page: int, overprint: bool = False) -> list[ImageObject]:
        """Image placements on a page; ``stream_sha256`` hashes the raw (encoded) stream bytes.

        Some PDFs draw a page's content several times with a small offset (a review copy over-
        printed two or three times; the text layer then reads "SSSeennssoorrss"). The same image
        stream drawn again within a few points of an earlier placement is the same placement
        and is dropped, unless ``overprint`` asks for every drawing."""
        from pdfminer.psexceptions import PSException

        p = self._page(page)
        out: list[ImageObject] = []
        for im in p.images:
            stream = im.get("stream")
            try:
                raw = stream.get_rawdata() if stream is not None else None
            except (PSException, ValueError, TypeError, OSError):
                raw = None  # a malformed stream must not abort extraction
            src = im.get("srcsize") or (None, None)
            box = (float(im["x0"]), float(im["top"]), float(im["x1"]), float(im["bottom"]))
            digest = hashlib.sha256(raw).hexdigest() if raw else None
            if not overprint and digest and any(
                    o.stream_sha256 == digest
                    and max(abs(a - b) for a, b in zip(o.bbox, box, strict=True)) <= OVERPRINT_PT
                    for o in out):
                continue
            out.append(ImageObject(
                page=page,
                bbox=(float(im["x0"]), float(im["top"]), float(im["x1"]), float(im["bottom"])),
                src_width=int(src[0]) if src[0] is not None else None,
                src_height=int(src[1]) if src[1] is not None else None,
                stream_sha256=hashlib.sha256(raw).hexdigest() if raw else None,
                name=im.get("name"),
            ))
        return out

    def graphics(self, page: int) -> list[Graphic]:
        p = self._page(page)
        out = []
        for kind, objs in (("line", p.lines), ("rect", p.rects), ("curve", p.curves),
                           ("image", p.images)):
            for o in objs:
                out.append(Graphic(kind=kind, page=page, bbox=(
                    float(o["x0"]), float(o["top"]), float(o["x1"]), float(o["bottom"]))))
        return out

    def paths(self, page: int) -> list[VectorPath]:
        """Every vector path on the page with points and style (images excluded)."""
        p = self._page(page)
        out = []
        for kind, objs in (("line", p.lines), ("rect", p.rects), ("curve", p.curves)):
            for o in objs:
                pts = [(float(x), float(y)) for x, y in (o.get("pts") or [])]
                path = o.get("path") or []
                out.append(VectorPath(
                    kind=kind, page=page,
                    bbox=(float(o["x0"]), float(o["top"]), float(o["x1"]), float(o["bottom"])),
                    pts=pts, stroke=bool(o.get("stroke")), fill=bool(o.get("fill")),
                    stroke_color=_color(o.get("stroking_color")),
                    fill_color=_color(o.get("non_stroking_color")),
                    linewidth=float(o.get("linewidth") or 0.0), dash=o.get("dash"),
                    bezier=any(seg and seg[0] == "c" for seg in path)))
        return out

    def text(self, page: int) -> str:
        return self._page(page).extract_text() or ""

    def text_quality(self, page: int) -> TextQuality:
        return assess_text(self.text(page), page)

    def image_array(self, page: int, image: ImageObject) -> Any:
        """Decoded RGB pixels (numpy uint8, H×W×3) of one image placement, at its native
        resolution; ``None`` if no matching image object can be decoded."""
        import numpy as np

        _, pdfium = _require_backends()
        doc = pdfium.PdfDocument(str(self.path))
        try:
            # match by pixel size; several images of one size on a page (a grid of sample
            # photos) are told apart by position, else by their order in the content stream.
            # Taking the first same-size object decoded one image's pixels for all of them, so
            # different photos looked identical.
            pg = doc[page - 1]
            height = pg.get_height()
            want = (image.src_width, image.src_height)
            cands = []
            for obj in pg.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE], max_depth=3):
                try:
                    size = tuple(obj.get_px_size())
                except Exception:       # noqa: BLE001, S112 - undecodable object
                    continue
                if size == want:
                    cands.append(obj)
            if not cands:
                return None
            best = cands[0]
            if len(cands) > 1:
                def dist(obj: Any) -> float:
                    try:
                        left, bottom, right, top = obj.get_pos()
                    except Exception:   # noqa: BLE001 - no position: unusable for matching
                        return float("inf")
                    box = (left, height - top, right, height - bottom)
                    return sum(abs(a - b) for a, b in zip(box, image.bbox, strict=True))
                near = sorted(cands, key=dist)
                if dist(near[0]) < 4.0 and (len(near) == 1 or dist(near[1]) >= 4.0):
                    best = near[0]
                else:           # form XObjects report local bounds: use the stream order
                    same = [o for o in self.image_objects(page, overprint=True)
                            if (o.src_width, o.src_height) == want]
                    k = next((i for i, o in enumerate(same) if o.bbox == image.bbox), 0)
                    best = cands[min(k, len(cands) - 1)]
            try:
                pil = best.get_bitmap(render=False).to_pil().convert("RGB")
            except Exception:       # noqa: BLE001 - undecodable filter: skip the image
                return None
            return np.array(pil, dtype=np.uint8, copy=True)   # own the pixels before close
        finally:
            doc.close()

    def render(self, page: int, dpi: int, out_dir: str | Path) -> Path:
        """Render one page to ``out_dir/p{page:04d}@{dpi}dpi.png`` and return the path."""
        _, pdfium = _require_backends()
        self._page(page)  # range check
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        target = out / render_name(page, dpi)
        doc = pdfium.PdfDocument(str(self.path))
        try:
            bitmap = doc[page - 1].render(scale=dpi / 72.0)
            bitmap.to_pil().save(target)
        finally:
            doc.close()
        return target
