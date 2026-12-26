from __future__ import annotations

from paperaudit.detectors import execute
from paperaudit.detectors.base import DetectorContext
from paperaudit.detectors.t0.dup_images import DupImagesIntra
from paperaudit.extract.images import ImageRecord


def rec(i: int, h: int, sha: str, hint: str = "photo_like", role: str = "content") -> ImageRecord:
    rot = ((h << 8) | (h >> 56)) & (2**64 - 1)
    return ImageRecord(page=1, index=i, bbox=(0, 0, 10, 10), px_width=100, px_height=100,
                       pixel_sha256=sha, phash={"identity": h, "rot90": rot}, role=role,
                       hint=hint, figure_id=f"Fig. {i}")


def run(*imgs: ImageRecord):
    return execute(DupImagesIntra(), DetectorContext(doc_id="D", images=list(imgs),
                                                     available={"images"}))


def test_exact_rotated_and_excluded():
    h = 0x0F0F_3355_AA00_FF11
    assert run(rec(1, h, "x"), rec(2, h, "x")).findings[0].extra["exact"]
    rotated = rec(2, 0, "y")
    rotated.phash = {"identity": 0x1234, "rot90": h}
    f = run(rec(1, h, "x"), rotated).findings
    assert f and f[0].extra["orientation"] == "rot90"
    assert run(rec(1, h, "x", hint="chart_like"), rec(2, h, "x", hint="chart_like")).findings == []
    assert run(rec(1, h, "x"), rec(2, ~h & (2**64 - 1), "z")).findings == []


def test_panel_crop_reuse_is_found(tmp_path):
    import pytest

    cv2 = pytest.importorskip("cv2")
    import numpy as np

    from paperaudit.extract.panels import panel_matches

    rng = np.random.default_rng(0)
    tex = cv2.GaussianBlur(rng.integers(0, 255, (400, 400), dtype=np.uint8), (3, 3), 0)
    other = cv2.GaussianBlur(rng.integers(0, 255, (300, 300), dtype=np.uint8), (3, 3), 0)
    fig = np.full((320, 680), 255, np.uint8)
    fig[10:310, 10:310] = tex[50:350, 50:350]                    # panel a
    crop = cv2.resize(tex[100:300, 100:300], (300, 300))          # panel b: zoomed crop of a
    fig[10:310, 370:670] = crop
    fig2 = np.full((320, 320), 255, np.uint8)
    fig2[10:310, 10:310] = other
    imgs = [("img1", "Fig. 1", 1, cv2.cvtColor(fig, cv2.COLOR_GRAY2RGB)),
            ("img2", "Fig. 2", 2, cv2.cvtColor(fig2, cv2.COLOR_GRAY2RGB))]
    tested, ms = panel_matches(imgs)
    assert tested == 3 and len(ms) == 1
    assert {ms[0]["a"].image_id, ms[0]["b"].image_id} == {"img1"} and ms[0]["scale"] != 1.0
    from paperaudit.extract.panels import registration_image

    path = registration_image(ms[0]["a"], ms[0]["b"], ms[0]["transform"],
                              tmp_path / "reg" / "p.png")
    reg = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    w = ms[0]["b"].gray.shape[1]
    diff = reg[:, 2 * w + 16:].astype(float)
    assert reg.shape == (ms[0]["b"].gray.shape[0], 3 * w + 16)
    assert np.median(diff) < 30          # the aligned copy agrees: difference panel is dark


def test_repeated_image_pairs_are_one_group() -> None:
    from paperaudit.detectors.t0.dup_images import merge_groups
    from paperaudit.detectors.tablekit import new_finding
    from paperaudit.models import Anchor, Category, Severity, Status

    def pair(a: str, b: str, sev: Severity, status: Status = Status.candidate) -> object:
        return new_finding("D", "dup.images_intra.v1", category=Category.data_reuse,
                           status=status, severity=sev,
                           anchors=[Anchor(doc_id="D", locator=f"Fig. 1 {a}", verbatim=""),
                                    Anchor(doc_id="D", locator=f"Fig. 1 {b}", verbatim="")],
                           observed=f"{a} and {b}", expected="x")

    fs = [pair("p1-img0", "p1-img1", Severity.minor), pair("p1-img1", "p1-img2", Severity.major),
          pair("p1-img0", "p1-img2[0,1]", Severity.minor), pair("p3-img5", "p4-img1", Severity.minor),
          pair("p2-img0", "p2-img1", Severity.info, Status.explained_benign)]
    out = merge_groups("D", "dup.images_intra.v1", fs)
    groups = [f for f in out if f.extra.get("images")]
    assert len(out) == 3 and len(groups) == 1
    g = groups[0]
    assert g.extra["images"] == ["p1-img0", "p1-img1", "p1-img2"] and g.severity == Severity.major
