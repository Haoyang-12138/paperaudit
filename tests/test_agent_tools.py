"""AGT-01 / AGT-02 on real pipeline runs of two synthetic papers."""
from __future__ import annotations

import json

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent.evidence import AgentIssue, NumberCheck, Quote, verify
from paperaudit.agent.tools import PaperHandle, Toolbox
from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.models import Severity
from paperaudit.pipeline import run_pdf

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-37.000"])]   # last cell should be -34.450


@pytest.fixture(scope="module")
def tb(tmp_path_factory: pytest.TempPathFactory) -> Toolbox:
    d = tmp_path_factory.mktemp("agent")
    papers = {}
    for name, rows in (("a", ROWS), ("b", [("Other", ["-31.427", "-9.551", "-12.730"])])):
        pdf = d / f"{name}.pdf"
        _write_pdf(pdf, _paper(f"Synthetic agent study {name}", f"10.5555/agent.{name}",
                               "alloy 5083", rows, FILLER_REFS))
        run_pdf(pdf, d / name, evidence=False)
        papers[name] = PaperHandle.from_run(name, d / name)
    return Toolbox(papers, d / "agent_log.jsonl", needs_path=d / "needs.md")


def _cell(tb: Toolbox, row: str, col_prefix: str) -> str:
    cells = tb.call("get_table", paper="a", table="Table 1")["cells"]
    return next(c["value_id"] for c in cells if c["row"] == row and c["col"].startswith(col_prefix))


def test_tools(tb: Toolbox) -> None:
    info = tb.call("paper_info", paper="a")
    assert info["pages"] == 1 and "Table 1" in info["tables"]
    assert "alloy 5083" in tb.call("read_page", paper="a", page=1)["text"]
    assert tb.call("find_text", paper="a", query="Rate savings")["hits"]
    hits = tb.call("search_value", raw="-31.427")["hits"]
    assert {h["paper"] for h in hits} == {"a", "b"}
    a, b = _cell(tb, "Baseline", "Set C"), _cell(tb, "Proposed", "Set C")
    out = tb.call("compute", paper="a", expr="(x + y) / 2", inputs={"x": a, "y": b})
    assert out["value"] == pytest.approx(-34.4495)
    assert "error" in tb.call("compute", paper="a", expr="__import__('os')", inputs={})
    assert "error" in tb.call("nope")
    tb.call("request_file", description="SI of paper a", reason="Table S2 is cited")
    assert "SI of paper a" in tb.needs_path.read_text("utf-8")      # type: ignore[union-attr]
    log = [json.loads(x) for x in tb.log_path.read_text("utf-8").splitlines()]
    assert all(e["result_id"] in tb.results for e in log)


def _check(tb: Toolbox, stated: str) -> NumberCheck:
    return NumberCheck(paper="a", expr="(x + y) / 2", stated=stated,
                       inputs={"x": _cell(tb, "Baseline", "Set C"),
                               "y": _cell(tb, "Proposed", "Set C")})


def test_verified_number_mismatch_is_major_at_most(tb: Toolbox) -> None:
    issue = AgentIssue(paper="a", title="Average row", proposed_severity=Severity.critical,
                       claim="The average in set C does not equal the mean of the rows above.",
                       numbers=[_check(tb, "-37.000")],
                       quotes=[Quote(paper="a", page=1, text="Rate savings measured on")])
    f, _ = verify(issue, tb)
    assert f is not None and f.severity == Severity.major
    assert f.extra["require_human"] and f.detector == "agent.investigate.v1"


def test_rejections(tb: Toolbox) -> None:
    fake_quote = AgentIssue(paper="a", title="t", claim="c",
                            quotes=[Quote(paper="a", page=1, text="measured on titanium foam")])
    assert verify(fake_quote, tb)[0] is None
    fake_tool = AgentIssue(paper="a", title="t", claim="c", tool_results=["R-deadbeef"])
    assert verify(fake_tool, tb)[0] is None
    # the model's arithmetic is wrong: recomputed value agrees with the printed one
    wrong = AgentIssue(paper="a", title="t", claim="c", numbers=[_check(tb, "-34.450")])
    f, notes = verify(wrong, tb)
    assert f is None and any("agrees" in n for n in notes)
    verdict = AgentIssue(paper="a", title="Fabricated table", claim="c",
                         quotes=[Quote(paper="a", page=1, text="Rate savings measured on")])
    assert verify(verdict, tb)[0] is None


def test_quote_only_capped_at_minor(tb: Toolbox) -> None:
    issue = AgentIssue(paper="a", title="Unclear material", claim="c",
                       proposed_severity=Severity.major,
                       quotes=[Quote(paper="a", text="Rate savings measured on")])
    f, _ = verify(issue, tb)
    assert f is not None and f.severity == Severity.minor and f.anchors[0].page == 1
