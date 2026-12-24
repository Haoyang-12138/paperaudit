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
                           FILLER_REFS, abstract_extra=(" The probe uncertainty is 1.5 um. The run "
                                                         "took 2.5 hours. The zero-point "
                                                         "uncertainty is 0.0 um.")))
    run_pdf(pdf, tmp_path / "p", evidence=False)
    return Toolbox({"p": PaperHandle.from_run("p", tmp_path / "p")}, tmp_path / "log.jsonl")


def _ids(tb):  # type: ignore[no-untyped-def]
    cells = tb.call("get_table", paper="p", table="Table 1")["cells"]
    return {(c["row"], c["col"][:5]): c["value_id"] for c in cells}


def test_compare_values_is_a_lead_and_counts_only_distinct_pairs(tb) -> None:  # type: ignore[no-untyped-def]
    from paperaudit.agent.evidence import AgentIssue, verify
    from paperaudit.models import Severity

    v = _ids(tb)
    cols = ("Set A", "Set B", "Set C")
    a, b = v[("Probe", "Set A")], v[("Camera", "Set A")]
    for pairs in ([[a, a]] * 3, [[a, b]] * 3, [[a, b], [b, a], [a, b]]):
        r = tb.call("compare_values", paper="p", pairs=pairs, scale_b=1000, uncertainty="1.5")
        assert r["n_pairs"] <= 1 and not r.get("agreement_beyond_stated_uncertainty")
        assert r["dropped"]
    # an operand reused in a second pair is not a new observation
    r = tb.call("compare_values", paper="p", scale_b=1000, uncertainty="1.5",
                pairs=[[a, b], [a, v[("Camera", "Set B")]]])
    assert r["n_pairs"] == 1 and r["dropped"][0]["why"] == "operand already used"
    tight = [[v[("Probe", c)], v[("Camera", c)]] for c in cols]
    # a printed number that is not an uncertainty, a zero uncertainty, one not printed
    for u in ("2.5", "0.0", "15"):
        r = tb.call("compare_values", paper="p", pairs=tight, scale_b=1000, uncertainty=u)
        assert r["uncertainty"]["verified"] is False, u
        assert "agreement_beyond_stated_uncertainty" not in r
    # distinct pairs and a printed uncertainty: the agreement is computed — as a lead
    r = tb.call("compare_values", paper="p", pairs=tight, scale_b=1000, uncertainty="1.5")
    assert r["uncertainty"]["verified"] and r["agreement_beyond_stated_uncertainty"] is True
    f, notes = verify(AgentIssue(paper="p", title="t", claim="two methods agree too well",
                                 tool_results=[r["result_id"]],
                                 proposed_severity=Severity.major), tb)
    assert f is not None and f.severity == Severity.minor and any("lead" in n for n in notes)
    loose = [[v[("Other", c)], v[("Camera", c)]] for c in cols]
    r2 = tb.call("compare_values", paper="p", pairs=loose, scale_b=1000, uncertainty="1.5")
    assert r2["agreement_beyond_stated_uncertainty"] is False


@pytest.fixture
def fit_tb(tmp_path: Path):  # type: ignore[no-untyped-def]
    pytest.importorskip("pdfplumber")
    pytest.importorskip("reportlab")
    from paperaudit.agent.tools import PaperHandle, Toolbox
    from paperaudit.eval.inject import _write_pdf
    from paperaudit.eval.set_inject import FILLER_REFS, _paper
    from paperaudit.pipeline import run_pdf

    rng = random.Random(4)
    rows = []
    for i in range(10):
        x = 1.5 + 0.7 * i
        exact = 10 * math.tan(math.radians(20 - x))            # a "design" model
        noisy = exact + rng.gauss(0, 0.05)
        rows.append((f"Hole {i + 1}", [f"{x:.3f}", f"{exact:.4f}", f"{noisy:.4f}"]))
    pdf = tmp_path / "f.pdf"
    _write_pdf(pdf, _paper("Synthetic fit study", "10.5555/fit", "alloy 5083", rows,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "f", evidence=False)
    return Toolbox({"f": PaperHandle.from_run("f", tmp_path / "f")}, tmp_path / "log.jsonl")


def test_fit_is_a_lead_and_refuses_leakage(fit_tb) -> None:  # type: ignore[no-untyped-def]
    from paperaudit.agent.evidence import AgentIssue, verify
    from paperaudit.models import Severity

    cells = fit_tb.call("get_table", paper="f", table="Table 1")["cells"]
    cols = sorted({c["col"] for c in cells})
    by = {(c["row"], c["col"]): c["value_id"] for c in cells}
    raw = {c["value_id"]: c["raw"] for c in cells}
    rows_ = sorted({c["row"] for c in cells}, key=lambda r: int(r.split()[-1]))

    def rows(ycol: str) -> list[dict]:
        return [{"x": by[(r, cols[0])], "y": by[(r, ycol)]} for r in rows_]

    exact = fit_tb.call("fit", paper="f", rows=rows(cols[1]), target="y",
                        features=["tan(radians(20 - x))"])
    assert exact["fits_within_rounding"] is True and abs(exact["coefficients"][0] - 10) < 1e-3
    assert exact["rank"] == 2 and exact["dof"] == 8
    noisy = fit_tb.call("fit", paper="f", rows=rows(cols[2]), target="y",
                        features=["tan(radians(20 - x))"])
    assert noisy["fits_within_rounding"] is False
    # even an exact fit is a lead: the cap stays minor
    f, _ = verify(AgentIssue(paper="f", title="t", claim="reproduced exactly by design model",
                             tool_results=[exact["result_id"]],
                             proposed_severity=Severity.major), fit_tb)
    assert f is not None and f.severity == Severity.minor
    # the reviewer's four leakage cases
    self_fit = fit_tb.call("fit", paper="f", rows=rows(cols[1]), target="y", features=["y"])
    assert "error" in self_fit
    alias = [{"x": r["y"], "y": r["y"]} for r in rows(cols[1])]
    assert "error" in fit_tb.call("fit", paper="f", rows=alias, target="y", features=["x"])
    repeated = [rows(cols[1])[0]] * 10
    assert "error" in fit_tb.call("fit", paper="f", rows=repeated, target="y", features=["x"])
    typed = [{"x": float(raw[r["y"]]), "y": r["y"]} for r in rows(cols[1])]
    t = fit_tb.call("fit", paper="f", rows=typed, target="y", features=["x"])
    assert t["agent_supplied_row_values"] == ["x"] and t["role"] == "lead"
    f, _ = verify(AgentIssue(paper="f", title="t", claim="c", tool_results=[t["result_id"]],
                             proposed_severity=Severity.major), fit_tb)
    assert f is None or f.severity == Severity.minor
    # too few rows, code instead of an expression
    assert "error" in fit_tb.call("fit", paper="f", rows=rows(cols[1])[:4], target="y",
                                  features=["x"])
    assert "error" in fit_tb.call("fit", paper="f", rows=rows(cols[1]), target="y",
                                  features=["__import__('os').system('true')"])
