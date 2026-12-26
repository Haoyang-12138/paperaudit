"""dup.images_intra — repeated experimental images within one paper (DET-09, v1).

Whole image objects only: identical decoded pixels, or a perceptual hash within 6 bits under
any of 8 orientations (rotations, mirrors). Logos, decorative images and chart-like bitmaps
(mostly white: plots, schematics) are excluded — the reviews found image checks pay only on
experimental images. A repeat may be legitimate (the same micrograph shown again and said so);
the finding lists that as the explanation to check. Panel-level (cropped) reuse is T1-03.
"""

from __future__ import annotations

import re
from typing import Any

from ...models import Anchor, Category, DetectorRun, Severity, Status, Tier
from ..base import DetectorContext, register
from ..tablekit import make_run, new_finding


@register
class DupImagesIntra:
    id = "dup.images_intra.v1"
    tier = Tier.T0
    requires = frozenset({"images"})
    description = "Repeated experimental images (exact, near, rotated or mirrored)"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.images)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        from ...extract.images import similar_pairs

        pool = [r for r in ctx.images if r.role == "content" and r.hint != "chart_like"]
        by_id = {r.id: r for r in pool}
        pairs = similar_pairs(pool)
        n = len(pool)
        findings = []
        for p in pairs:
            a, b = by_id[p.a], by_id[p.b]
            transformed = p.orientation != "identity"
            # panels of one figure that look alike but are not pixel copies are usually one
            # object at successive processing steps (a dilation or filtering series)
            series = (not p.exact and not transformed and a.figure_id is not None
                      and a.figure_id == b.figure_id)
            findings.append(new_finding(
                ctx.doc_id, self.id, category=Category.data_reuse,
                status=Status.explained_benign if series else Status.candidate,
                severity=(Severity.info if series else
                          Severity.major if (p.exact or transformed) else Severity.minor),
                anchors=[Anchor(doc_id=ctx.doc_id, page=a.page, bbox=a.bbox,
                                locator=f"{a.figure_id or 'image'} {a.id}", verbatim=""),
                         Anchor(doc_id=ctx.doc_id, page=b.page, bbox=b.bbox,
                                locator=f"{b.figure_id or 'image'} {b.id}", verbatim="")],
                observed=(f"{a.id} ({a.figure_id or '?'}) and {b.id} ({b.figure_id or '?'}) "
                          + ("have identical pixels" if p.exact else
                             f"match within {p.distance}/64 hash bits"
                             + (f" after {p.orientation}" if transformed else ""))),
                expected="different samples/conditions give different images",
                benign_explanations_tried=["logos, decorative and chart-like images excluded"]
                + ([("near-identical (not pixel-identical) panels of one figure: one object at "
                     "successive steps")] if series else []),
                missing=["is the repeat stated (same sample shown twice)? compare the captions",
                         "inspect both images side by side"],
                extra={"distance": p.distance, "orientation": p.orientation, "exact": p.exact},
            ))
        p_tested, p_note = self._panels(ctx, pool, findings, {(p.a, p.b) for p in pairs})
        findings = merge_groups(ctx.doc_id, self.id, findings)
        return make_run(self, ctx.doc_id, n * (n - 1) // 2 + p_tested, findings,
                        f"{n} experimental-looking whole images compared pairwise "
                        f"(8 orientations); {p_note}")

    def _panels(self, ctx: DetectorContext, pool: list[Any], findings: list[Any],
                whole: set[tuple[str, str]]) -> tuple[int, str]:
        pdf = ctx.config.get("pdf")
        try:
            import cv2  # noqa: F401
        except ImportError:
            return 0, "panel crops not compared (OpenCV not installed)"
        if not pdf or not pool:
            return 0, "panel crops not compared (no images)"
        from ...extract.panels import panel_matches
        from ...extract.pdf import PdfDocument

        arrays = []
        used: set[tuple[int, int]] = set()     # (page, object index): each placement once
        with PdfDocument(pdf) as doc:
            for r in pool:
                if getattr(r, "parts", None):          # a figure reassembled from strips
                    from ...extract.images import composite_array

                    arr = composite_array(pdf, r)
                    if arr is not None:
                        arrays.append((r.id, r.figure_id, r.page, arr))
                    continue
                im, key = _placement(doc.image_objects(r.page), r, used)
                arr = doc.image_array(r.page, im) if im is not None else None
                if arr is not None and key is not None:
                    used.add(key)
                    arrays.append((r.id, r.figure_id, r.page, arr))
        tested, matches = panel_matches(arrays)
        for m in matches:
            a, b = m["a"], m["b"]
            if a.image_id == b.image_id and a.id == b.id:
                continue        # a panel compared with itself is not a repeat
            if a.image_id != b.image_id and ((a.image_id, b.image_id) in whole
                                             or (b.image_id, a.image_id) in whole):
                continue        # already reported as a whole-image repeat
            reg = None
            work = ctx.config.get("work_dir")
            if work:
                from pathlib import Path

                from ...extract.panels import registration_image

                try:
                    reg = str(registration_image(
                        a, b, m["transform"],
                        Path(work) / "registration" / f"panel_{len(findings):03d}.png"))
                except Exception:  # noqa: BLE001 - the picture is a convenience only
                    reg = None
            findings.append(new_finding(
                ctx.doc_id, self.id, category=Category.data_reuse, severity=Severity.major,
                anchors=[Anchor(doc_id=ctx.doc_id, page=a.page, locator=f"{a.figure or 'image'} "
                                f"{a.id}", verbatim=""),
                         Anchor(doc_id=ctx.doc_id, page=b.page, locator=f"{b.figure or 'image'} "
                                f"{b.id}", verbatim="")],
                observed=(f"panel {a.id} reappears in {b.id}: {m['inliers']} matched features "
                          f"({m['ratio']:.0%} consistent) under one transform (scale "
                          f"{m['scale']}, rotation {m['angle']}°); aligned pixels correlate "
                          f"{m['ncc']} over {m['overlap']:.0%} of the smaller panel"),
                expected="different panels show different fields of view",
                benign_explanations_tried=[("feature matches must agree on one similarity "
                                            "transform (RANSAC)"),
                                           "shared axes/labels excluded by pixel correlation",
                                           "mostly white (chart) panels skipped"],
                missing=["overlapping fields of view stated (e.g. a zoomed inset)?",
                         "inspect both panels side by side"
                         + (" (registration image: panel, aligned copy, difference)"
                            if reg else "")],
                extra={**{k: v for k, v in m.items() if k not in ("a", "b")},
                       **({"registration_png": reg} if reg else {})},
            ))
        return tested, f"{tested} panel pairs compared (ORB + RANSAC)"


SEV_RANK = {Severity.info: 0, Severity.minor: 1, Severity.major: 2, Severity.critical: 3}


def _image_of(anchor: Any) -> str:
    """The image an anchor points at ('Fig. 2 p3-img1[0,1]' → 'p3-img1')."""
    return re.sub(r"\[.*\]$", "", anchor.locator.split()[-1])


def merge_groups(doc_id: str, detector: str, findings: list[Any]) -> list[Any]:
    """One root cause per group of repeated images: open pair findings that share images are
    merged into one finding listing every image and pair (six copies of one picture used to
    give fifteen findings). Benign (explained) pairs stay as they are."""
    open_f = [f for f in findings if f.status == Status.candidate]
    rest = [f for f in findings if f.status != Status.candidate]
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in open_f:
        a, b = (_image_of(an) for an in f.anchors[:2])
        parent[find(a)] = find(b)
    groups: dict[str, list[Any]] = {}
    for f in open_f:
        groups.setdefault(find(_image_of(f.anchors[0])), []).append(f)
    out = list(rest)
    for members in groups.values():
        if len(members) == 1:
            out.append(members[0])
            continue
        images = sorted({_image_of(an) for f in members for an in f.anchors[:2]},
                        key=lambda x: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", x)])
        top = max(members, key=lambda f: SEV_RANK.get(f.severity, 0))
        seen: set[str] = set()
        anchors = []
        for f in members:
            for an in f.anchors[:2]:
                if _image_of(an) not in seen:
                    seen.add(_image_of(an))
                    anchors.append(an)
        out.append(new_finding(
            doc_id, detector, category=Category.data_reuse, status=Status.candidate,
            severity=top.severity, anchors=anchors[:12],
            observed=(f"{len(images)} images form one group of repeats ({len(members)} pairs): "
                      + ", ".join(images[:12]) + (" …" if len(images) > 12 else "")
                      + f"; strongest pair: {top.observed}"),
            expected=top.expected,
            benign_explanations_tried=top.benign_explanations_tried,
            missing=top.missing,
            extra={"images": images, "pairs": [f.observed for f in members]},
        ))
    return out


def _placement(objs: list[Any], r: Any, used: set[tuple[int, int]]) -> tuple[Any, Any]:
    """The image placement of record ``r``: same pixel size, nearest bounding box, not
    already taken by another record. Two images of the same size on one page used to map to
    the first placement both times, so an image was compared with itself."""
    best, key, dist = None, None, float("inf")
    for i, o in enumerate(objs):
        if (o.src_width, o.src_height) != (r.px_width, r.px_height) or (r.page, i) in used:
            continue
        d = sum(abs(a - b) for a, b in zip(o.bbox, r.bbox, strict=True)) if r.bbox else 0.0
        if d < dist:
            best, key, dist = o, (r.page, i), d
    return best, key
