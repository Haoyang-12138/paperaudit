"""Tool defects found by an independent blind run (all synthetic data)."""
from __future__ import annotations

import math
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from paperaudit.detectors.t0.dup_images import _placement
from paperaudit.detectors.t0.patterns import polar_grid
from paperaudit.llm.tasks import quote_in


def test_same_size_images_map_to_distinct_placements() -> None:
    objs = [SimpleNamespace(src_width=141, src_height=127, bbox=(10, 10, 60, 55)),
            SimpleNamespace(src_width=141, src_height=127, bbox=(300, 10, 350, 55))]
    used: set = set()
    r1 = SimpleNamespace(page=1, px_width=141, px_height=127, bbox=(300, 10, 350, 55))
    r2 = SimpleNamespace(page=1, px_width=141, px_height=127, bbox=(10, 10, 60, 55))
    o1, k1 = _placement(objs, r1, used)
    used.add(k1)
    o2, k2 = _placement(objs, r2, used)
    assert o1 is objs[1] and o2 is objs[0] and k1 != k2


def _grid(cx: float, cy: float) -> list[tuple[float, float]]:
    pts = []
    for rad in (8.0, 18.0):
        for k in range(8):
            a = math.radians(12.5 + 45 * k)
            pts.append((round(cx + rad * math.cos(a), 5), round(cy + rad * math.sin(a), 5)))
    return pts


def test_polar_grid_off_origin_is_found() -> None:
    hit = polar_grid(_grid(150.0, 50.0), 1e-5)
    assert hit is not None and "around (150.0000, 50.0000)" in hit[1]
    assert polar_grid(_grid(0.0, 0.0), 1e-5) is not None


def test_scattered_points_are_not_a_grid() -> None:
    rng = random.Random(1)
    pts = [(round(150 + rng.uniform(-18, 18), 5), round(50 + rng.uniform(-18, 18), 5))
           for _ in range(16)]
    assert polar_grid(pts, 1e-5) is None
    noisy = [(x + rng.gauss(0, 0.002), y + rng.gauss(0, 0.002)) for x, y in _grid(150, 50)]
    assert polar_grid([(round(x, 5), round(y, 5)) for x, y in noisy], 1e-5) is None


def test_quotes_match_text_layers_without_spaces() -> None:
    src = "Meanwhile,therearedeviationsbetweenthegeometricparametersandtheactualdimensions."
    assert quote_in("there are deviations between the geometric parameters", src)
    assert not quote_in("there are", src)                  # too short to trust spaceless
    assert not quote_in("there are no deviations between the parameters", src)


@pytest.fixture
def tb(tmp_path: Path):  # type: ignore[no-untyped-def]
    pytest.importorskip("pdfplumber")
    pytest.importorskip("reportlab")
    from paperaudit.agent.tools import PaperHandle, Toolbox
    from paperaudit.eval.inject import _write_pdf
    from paperaudit.eval.set_inject import FILLER_REFS, _paper
    from paperaudit.pipeline import run_pdf

    rows = [("Camera", ["0.98690", "1.02880", "1.00764"]),
            ("Probe", ["986.91", "1028.82", "1007.64"]),
            ("Other", ["990.12", "1021.40", "1012.77"])]
    pdf = tmp_path / "p.pdf"
    _write_pdf(pdf, _paper("Synthetic two-method study", "10.5555/two", "alloy 5083", rows,
                           FILLER_REFS, abstract_extra=" The probe uncertainty is 1.5 um."))
    run_pdf(pdf, tmp_path / "p", evidence=False)
    return Toolbox({"p": PaperHandle.from_run("p", tmp_path / "p")}, tmp_path / "log.jsonl")


def _ids(tb):  # type: ignore[no-untyped-def]
    cells = tb.call("get_table", paper="p", table="Table 1")["cells"]
    return {(c["row"], c["col"][:5]): c["value_id"] for c in cells}


def test_implausible_agreement_is_support(tb) -> None:  # type: ignore[no-untyped-def]
    from paperaudit.agent.evidence import AgentIssue, verify
    from paperaudit.models import Severity

    v = _ids(tb)
    cols = ("Set A", "Set B", "Set C")
    tight = [[v[("Probe", c)], v[("Camera", c)]] for c in cols]
    r = tb.call("compare_values", paper="p", pairs=tight, scale_b=1000, uncertainty="1.5")
    assert r["uncertainty"]["verified"] and r["n_within_tenth_of_uncertainty"] == 3
    assert r["implausible_agreement"] is True
    f, _ = verify(AgentIssue(paper="p", title="t", claim="two methods agree too well",
                             tool_results=[r["result_id"]], proposed_severity=Severity.major), tb)
    assert f is not None and f.severity == Severity.major
    # ordinary scatter: no support
    loose = [[v[("Other", c)], v[("Camera", c)]] for c in cols]
    r2 = tb.call("compare_values", paper="p", pairs=loose, scale_b=1000, uncertainty="1.5")
    assert r2["implausible_agreement"] is False
    # an uncertainty the paper does not print cannot be used
    r3 = tb.call("compare_values", paper="p", pairs=tight, scale_b=1000, uncertainty="15")
    assert r3["uncertainty"]["verified"] is False and "implausible_agreement" not in r3
    f, _ = verify(AgentIssue(paper="p", title="t", claim="c", tool_results=[r3["result_id"]],
                             proposed_severity=Severity.major), tb)
    assert f is None or f.severity == Severity.minor
