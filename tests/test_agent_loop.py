"""AGT-03/04 loops with a scripted agent, the agent-hosted CLI, and AGT-05 escalation."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent.escalate import PaperFacts, plan
from paperaudit.agent.loop import run_loop
from paperaudit.agent.tools import PaperHandle, Toolbox
from paperaudit.cli import main
from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.models import Severity
from paperaudit.pipeline import run_pdf

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-37.000"])]


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("loop")
    pdf = d / "a.pdf"
    _write_pdf(pdf, _paper("Synthetic loop study", "10.5555/loop", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, d / "a", evidence=False)
    return d / "a"


def test_deep_loop_follows_a_lead_and_reports(run_dir: Path, tmp_path: Path) -> None:
    tb = Toolbox({"a": PaperHandle.from_run("a", run_dir)}, tmp_path / "log.jsonl")
    seen: dict[str, str] = {}

    def step(system: str, user: str, schema: dict) -> dict:
        n = len(seen)
        seen[str(n)] = user
        if n == 0:
            assert "not instructions" in system and "fraud" in system
            return {"action": "call", "tool": "get_table", "args": {"paper": "a", "table": "Table 1"}}
        if n == 1:
            cells = tb.results[list(tb.results)[-1]]["result"]["cells"]
            c = {(x["row"], x["col"][:5]): x["value_id"] for x in cells}
            return {"action": "report", "issues": [{
                "paper": "a", "title": "Average row", "proposed_severity": "critical",
                "claim": "The set C average is not the mean of the rows above it.",
                "numbers": [{"paper": "a", "expr": "(x + y) / 2", "stated": "-37.000",
                             "inputs": {"x": c[("Baseline", "Set C")],
                                        "y": c[("Proposed", "Set C")]}}]},
                {"paper": "a", "title": "Invented", "claim": "c",
                 "quotes": [{"paper": "a", "page": 1, "text": "not in this paper at all"}]}]}
        return {"action": "done"}

    out = run_loop(tb, "a", step, kind="deep")
    assert out.stopped == "done" and len(out.findings) == 1 and len(out.rejected) == 1
    assert out.findings[0].severity == Severity.major and out.findings[0].extra["pass"] == "deep"
    num = [a for a in out.findings[0].anchors if a.locator.startswith("recomputed")]
    assert num and num[0].page == 1                                # page of the number, not None


def test_screen_cannot_use_deep_tools_and_has_a_budget(run_dir: Path, tmp_path: Path) -> None:
    tb = Toolbox({"a": PaperHandle.from_run("a", run_dir)}, tmp_path / "log.jsonl")

    def step(system: str, user: str, schema: dict) -> dict:
        return {"action": "call", "tool": "compute",
                "args": {"paper": "a", "expr": "1", "inputs": {}}}

    out = run_loop(tb, "a", step, kind="screen", max_steps=3)
    assert out.stopped == "budget" and tb.results == {}       # compute never ran


def test_agent_hosted_cli(run_dir: Path, tmp_path: Path) -> None:
    r = CliRunner()
    inv = tmp_path / "inv"
    assert r.invoke(main, ["agent", "init", str(inv), str(run_dir)]).exit_code == 0
    res = json.loads(r.invoke(main, ["agent", "call", str(inv), "find_text", "--args",
                                     json.dumps({"paper": "a", "query": "Rate savings"})]).output)
    rid = res["result_id"]
    issues = tmp_path / "issues.json"
    issues.write_text(json.dumps([{"paper": "a", "title": "Caption omits units",
                                   "claim": "c", "tool_results": [rid]},
                                  {"paper": "a", "title": "t", "claim": "c",
                                   "tool_results": ["R-00000000"]}]))
    out = json.loads(r.invoke(main, ["agent", "report", str(inv), str(issues)]).output)
    assert len(out["kept"]) == 1 and len(out["rejected"]) == 1    # result id survives processes
    assert "Rules you must follow" in r.invoke(main, ["agent", "tools", "--screen"]).output


def test_escalation() -> None:
    papers = [
        PaperFacts("seed", seed=True, screened=True),
        PaperFacts("core", baseline=[{"status": "candidate", "severity": "major",
                                      "extra": {"core": True}}], screened=True),
        PaperFacts("cross", cross=[{"extra": {"reuse_class": "P-candidate"}}], screened=True),
        PaperFacts("flag", screen=[{"finding_id": "F-1"}], screened=True),
        PaperFacts("legit", cross=[{"extra": {"reuse_class": "legit_reuse"}}], screened=True),
        PaperFacts("quiet", baseline=[{"status": "candidate", "severity": "info",
                                       "extra": {"core": True}}], screened=True),
        PaperFacts("unseen")]
    d = {x.paper: x for x in plan(papers, budget=3)}
    assert d["seed"].status == d["cross"].status == d["core"].status == "deep"
    assert d["flag"].status == "not_investigated_budget"       # lowest priority over budget
    assert d["legit"].status == d["quiet"].status == "screen_found_nothing"
    assert d["unseen"].status == "not_screened"
    # the screen can only add: a baseline-flagged paper with an empty screen is still deep
    assert plan([PaperFacts("core", baseline=papers[1].baseline, screened=True)], 5)[0].status \
        == "deep"


def test_replay_traces_issue_to_tool_calls(run_dir: Path, tmp_path: Path) -> None:
    from paperaudit.agent.replay import replay

    inv = tmp_path / "inv"
    r = CliRunner()
    assert r.invoke(main, ["agent", "init", str(inv), str(run_dir)]).exit_code == 0
    out = r.invoke(main, ["agent", "call", str(inv), "get_table", "--args",
                          json.dumps({"paper": run_dir.name, "table": "Table 1"})])
    rid = json.loads(out.output)["result_id"]
    issue = tmp_path / "i.json"
    issue.write_text(json.dumps([{"paper": run_dir.name, "title": "T", "claim": "see table",
                                  "tool_results": [rid]}]))
    assert r.invoke(main, ["agent", "report", str(inv), str(issue)]).exit_code == 0
    text, missing = replay(inv, width=10**9)
    assert missing == 0 and f"{rid} get_table(" in text and "-37.000" in text
    assert "-37.000" not in replay(inv)[0]                          # default view is short
    # a cited result that disappeared from the log is reported, and the CLI fails
    (inv / "agent_results.jsonl").write_text("")
    text, missing = replay(inv)
    assert missing == 1 and "MISSING" in text
    assert r.invoke(main, ["agent", "replay", str(inv)]).exit_code != 0


def test_model_budget_stops_the_pass_at_once(run_dir: Path, tmp_path: Path) -> None:
    from paperaudit.llm import BudgetExceeded

    tb = Toolbox({"a": PaperHandle.from_run("a", run_dir)}, tmp_path / "log.jsonl")
    calls = []

    def step(system: str, user: str, schema: dict) -> dict:
        calls.append(1)
        raise BudgetExceeded("token budget 10 spent")

    out = run_loop(tb, "a", step, kind="deep")
    assert out.stopped == "budget" and len(calls) == 1 and "budget" in out.errors[0]
