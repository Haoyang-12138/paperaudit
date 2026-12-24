"""api mode end to end through the CLI with the scripted provider (no model, no network)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent.loop import run_loop
from paperaudit.agent.tools import PaperHandle, Toolbox
from paperaudit.cli import main
from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.llm import ProviderError

GOOD = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-34.450"])]
BAD = GOOD[:2] + [("Average", ["-20.770", "-28.295", "-37.000"])]


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    assert CliRunner().invoke(main, ["case", "init", "c1"]).exit_code == 0
    c = tmp_path / "cases" / "c1"
    (c / "corpus").mkdir()
    _write_pdf(c / "inbox" / "seed.pdf", _paper("Synthetic dry run seed", "10.5555/dry.s",
                                                "alloy 5083", GOOD, FILLER_REFS))
    _write_pdf(c / "corpus" / "other.pdf", _paper("Synthetic dry run other", "10.5555/dry.o",
                                                  "alloy 6061", BAD, FILLER_REFS))
    return c


def test_api_mode_dry_run(case: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def reads(paper: str) -> list[dict]:
        w = f"investigation: {paper}"
        return [{"when": w, "answer": {"action": "call", "tool": "read_page",
                                       "args": {"paper": paper, "page": 1}}},
                {"when": w, "answer": {"action": "call", "tool": "get_table",
                                       "args": {"paper": paper, "table": "Table 1"}}}]

    issue = {"paper": "other", "title": "Average row", "claim": "Set C average looks off.",
             "quotes": [{"paper": "other", "page": 1, "text": "Synthetic dry run other"}]}
    report = {"when": "investigation: other", "answer": {"action": "report", "issues": [issue]}}
    screen = reads("other") + [report] + reads("seed")
    deep = reads("other") + reads("seed") + [report]
    for role, items in (("ANNOTATOR", screen), ("PROPOSER", deep)):
        p = tmp_path / f"{role}.json"
        p.write_text(json.dumps(items))
        monkeypatch.setenv(f"PAPERAUDIT_{role}_SCRIPT", str(p))
    monkeypatch.setenv("PAPERAUDIT_PROVIDER", "scripted")
    monkeypatch.setenv("PAPERAUDIT_REFUTER_SCRIPT", str(tmp_path / "none.json"))
    (tmp_path / "none.json").write_text("[]")
    res = CliRunner().invoke(main, ["set", "run", str(case), "--agent", "api"])
    assert res.exit_code == 0, res.output
    plan = {d["paper"]: d for d in json.loads(res.output)["plan"]}
    assert plan["other"]["status"] == "deep" and plan["seed"]["status"] == "deep"
    md = (case / "work" / "set" / "CORPUS.md").read_text()
    assert "| other | investigated in depth |" in md and "1/1 pages" in md
    assert "refuter (scripted" in md and "no benign explanation found" in md
    assert "also found by the deep pass" in md          # same quote in both passes → merged
    log = (case / "work" / "set" / "agent" / "agent_results.jsonl").read_text().splitlines()
    recs = [json.loads(x) for x in log]
    assert {r["pass"] for r in recs if "result_id" in r} == {"screen", "deep"}
    # the API loop confirms delivery of what the model actually saw
    assert any("delivered" in r for r in recs)


def test_api_mode_without_provider_is_a_clear_error(case: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAPERAUDIT_PROVIDER", "scripted")
    monkeypatch.delenv("PAPERAUDIT_SCRIPT", raising=False)
    res = CliRunner().invoke(main, ["set", "run", str(case), "--agent", "api"])
    assert res.exit_code != 0 and "--agent api:" in res.output and "Traceback" not in res.output


def test_model_errors_abandon_the_pass_not_the_run(case: Path, tmp_path: Path) -> None:
    from paperaudit.pipeline import run_pdf

    run_pdf(case / "inbox" / "seed.pdf", tmp_path / "seed", evidence=False)
    tb = Toolbox({"seed": PaperHandle.from_run("seed", tmp_path / "seed")}, tmp_path / "l.jsonl")
    calls = {"n": 0}

    def flaky(system: str, user: str, schema: dict) -> dict:
        calls["n"] += 1
        if calls["n"] == 1:
            return "not json"   # type: ignore[return-value]
        raise ProviderError("HTTP 529 overloaded")

    out = run_loop(tb, "seed", flaky, kind="screen")
    assert out.stopped == "error" and len(out.errors) == 3 and calls["n"] == 3
    assert "TypeError" in out.errors[0] and "529" in out.errors[1]


def test_single_paper_run_goes_through_the_agent(case: Path, tmp_path: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    pdf = case / "corpus" / "other.pdf"
    # hosted (default): baseline + agent plan + AGENT_TODO for the agent
    out = tmp_path / "single"
    r = CliRunner().invoke(main, ["run", str(pdf), "--out", str(out), "--no-evidence",
                                  "--json", "--library", str(case / "inbox")])
    assert r.exit_code == 0, r.output
    s = json.loads(r.output)
    assert s["agent"]["mode"] == "hosted" and s["agent"]["plan"][0]["status"] == "deep"
    todo = (out / "agent" / "agent" / "AGENT_TODO.md").read_text()
    assert "## Screen these papers" in todo and "- other" in todo
    lib = json.loads((out / "agent" / "agent" / "library.json").read_text())
    assert "seed.pdf" in lib
    # api with the scripted provider: the screen reads, the deep pass reads and reports
    steps = [{"action": "call", "tool": "read_page", "args": {"paper": "other", "page": 1}},
             {"action": "call", "tool": "get_table",
              "args": {"paper": "other", "table": "Table 1"}}]
    deep = steps + [{"action": "report", "issues": [{
        "paper": "other", "title": "t", "claim": "c",
        "quotes": [{"paper": "other", "page": 1, "text": "Synthetic dry run other"}]}]}]
    for role, items in (("ANNOTATOR", steps), ("PROPOSER", deep), ("REFUTER", [])):
        p = tmp_path / f"{role}.json"
        p.write_text(json.dumps(items))
        monkeypatch.setenv(f"PAPERAUDIT_{role}_SCRIPT", str(p))
    monkeypatch.setenv("PAPERAUDIT_PROVIDER", "scripted")
    out2 = tmp_path / "single_api"
    r = CliRunner().invoke(main, ["run", str(pdf), "--out", str(out2), "--no-evidence",
                                  "--json", "--agent", "api"])
    assert r.exit_code == 0, r.output
    plan = json.loads(r.output)["agent"]["plan"][0]
    assert plan["status"] == "deep"
    md = (out2 / "agent" / "CORPUS.md").read_text()
    assert "| other | investigated in depth |" in md
    # off: baseline only, as before
    r = CliRunner().invoke(main, ["run", str(pdf), "--out", str(tmp_path / "off"),
                                  "--no-evidence", "--json", "--agent", "off"])
    assert r.exit_code == 0 and json.loads(r.output)["agent"] is None


def test_hosted_report_uses_the_same_completion_gate(case: Path, tmp_path: Path) -> None:
    pdf = case / "corpus" / "other.pdf"
    out = tmp_path / "h"
    r = CliRunner()
    assert r.invoke(main, ["run", str(pdf), "--out", str(out), "--no-evidence",
                           "--json"]).exit_code == 0
    inv = out / "agent" / "agent"
    empty = tmp_path / "empty.json"
    empty.write_text("[]")
    # zero reads: neither pass may be marked done
    for kind in ("screen", "deep"):
        res = r.invoke(main, ["agent", "report", str(inv), str(empty), "--pass", kind,
                              "--paper", "other"])
        assert res.exit_code == 0 and json.loads(res.output)["done"] is False
        assert "every page and every table is required" in json.loads(res.output)["not_done"]
    # a stale done marker written by hand is revalidated, not trusted
    (inv / "deep_done.json").write_text(json.dumps({"other": json.loads(
        (inv / "keys.json").read_text())["deep"]["other"]}))
    assert r.invoke(main, ["run", str(pdf), "--out", str(out), "--no-evidence",
                           "--json"]).exit_code == 0
    oc = json.loads((inv / "outcomes.json").read_text())
    assert oc["other"]["outcome"] != "nothing_found_deep"
    assert "other" not in json.loads((inv / "deep_done.json").read_text())
    # reading the page, then reporting, completes the pass
    res = r.invoke(main, ["agent", "call", str(inv), "read_page", "--pass", "deep",
                          "--args", '{"paper": "other", "page": 1}'])
    assert res.exit_code == 0 and json.loads(res.output)["next_offset"] is None
    # the page alone is not the full scope: the table is required too
    res = r.invoke(main, ["agent", "report", str(inv), str(empty), "--pass", "deep",
                          "--paper", "other"])
    assert json.loads(res.output)["done"] is False
    assert "every table" in json.loads(res.output)["not_done"]
    r.invoke(main, ["agent", "call", str(inv), "get_table", "--pass", "deep",
                    "--args", '{"paper": "other", "table": "Table 1"}'])
    res = r.invoke(main, ["agent", "report", str(inv), str(empty), "--pass", "deep",
                          "--paper", "other"])
    assert json.loads(res.output)["done"] is True
