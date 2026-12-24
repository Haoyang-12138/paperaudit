"""AGT-06: every paper in a set gets tier 1 (baseline + screen); escalation picks deep passes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from agent_helpers import next_read

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.fingerprint.corpus import run_set

SHARED = ("Proposed", ["-31.427", "-44.183", "-52.906"])


def _rows(k: int) -> list[tuple[str, list[str]]]:
    return [("Baseline", [f"-1{k}.11{k}", f"-1{k}.40{k}", f"-1{k}.99{k}"])]


@pytest.fixture(scope="module")
def pdfs(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    d = tmp_path_factory.mktemp("set")
    out = []
    specs = [("seed", "alloy 5083", _rows(1) + [SHARED]),
             ("reuse", "steel 316L", _rows(2) + [SHARED]),     # same row, other material
             ("other", "titanium Ti64", _rows(3) + [("Proposed", ["-7.513", "-8.624", "-9.735"])])]
    for i, (name, mat, rows) in enumerate(specs):
        p = d / f"{name}.pdf"
        _write_pdf(p, _paper(f"Synthetic study {name}", f"10.5555/s{i}", mat, rows, FILLER_REFS))
        out.append(p)
    return out


def _screen(calls: list[str]) -> Any:
    reported: set[str] = set()

    def step(system: str, user: str, schema: dict) -> dict:
        assert "Cross-paper matches involving this paper" in user   # context reaches the agent
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        calls.append(paper)
        nxt = next_read(user, paper)
        if nxt:
            return nxt
        if paper == "other" and paper not in reported:
            reported.add(paper)
            return {"action": "report", "issues": [{
                "paper": "other", "title": "Method text", "claim": "Check the method section.",
                "quotes": [{"paper": "other", "page": 1, "text": "Synthetic study other"}]}]}
        return {"action": "done"}
    return step


def test_hosted_mode_plans_every_paper_without_screening(pdfs: list[Path], tmp_path: Path) -> None:
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    st = {d["paper"]: d for d in s["plan"]}
    assert set(st) == {"seed", "reuse", "other"}
    assert st["seed"]["status"] == "deep" and "seed" in st["seed"]["reasons"]
    assert st["reuse"]["status"] == "deep"                         # cross-paper candidate
    assert st["other"]["status"] == "not_screened"                 # never "clean"
    assert s["fingerprint_only"] == []                             # baseline ran on every paper
    todo = (tmp_path / "set" / "agent" / "AGENT_TODO.md").read_text()
    assert "- other" in todo and "### reuse" in todo
    md = Path(s["report"]).read_text()
    assert "Investigation plan" in md and "(pending)" in md and "| other | not screened |" in md
    oc = json.loads((tmp_path / "set" / "agent" / "outcomes.json").read_text())
    assert oc["reuse"]["outcome"] == "issues" and oc["other"]["outcome"] == "baseline_only"
    assert oc["seed"]["doi"] == "10.5555/s0"


def test_api_mode_screens_all_and_deepens_only_escalated(pdfs: list[Path], tmp_path: Path) -> None:
    screened: list[str] = []
    deep_calls: list[str] = []

    def deep(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        nxt = next_read(user, paper)
        if nxt:
            return nxt
        deep_calls.append(user)
        return {"action": "done"}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], budget=2,
                screen_step=_screen(screened), deep_step=deep)
    st = {d["paper"]: d["status"] for d in s["plan"]}
    inv = tmp_path / "set" / "agent"
    assert sorted(json.loads((inv / "screened.json").read_text())) == ["other", "reuse", "seed"]
    assert st["seed"] == "deep" and st["reuse"] == "deep"
    # budget 2: the screen-only paper is ranked below and reported as such, not dropped
    assert st["other"] in {"not_investigated_budget", "screen_found_nothing"}
    assert len(deep_calls) == 2
    md = Path(s["report"]).read_text()
    assert "| seed | investigated in depth |" in md and "(pending)" not in md
    assert "Agent screen findings (1" in md                        # the verified screen issue
    # rerun is incremental: nothing screened or deepened twice
    n_screen, n_deep = len(screened), len(deep_calls)
    run_set(pdfs, tmp_path / "set", seed=pdfs[0], budget=2,
            screen_step=_screen(screened), deep_step=deep)
    assert (len(screened), len(deep_calls)) == (n_screen, n_deep)


class _Refuter:
    name, model = "otherfamily", "m"

    def __init__(self, contested: bool) -> None:
        self.contested, self.calls = contested, 0

    def complete_json(self, system: str, user: str, schema: dict, images: Any = None) -> dict:
        self.calls += 1
        return {"contested": self.contested,
                "reasons": [{"explanation": "could be a different definition", "quote": ""}]}


def _noop(system: str, user: str, schema: dict) -> dict:
    return {"action": "done"}


def test_refuter_marks_but_cannot_delete_agent_issues(pdfs: list[Path], tmp_path: Path) -> None:
    from paperaudit.llm.tasks import Resolver, TaskStore

    prov = _Refuter(contested=True)
    ref = Resolver(mode="api", store=TaskStore(tmp_path / "r"), provider=prov)
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=_screen([]), deep_step=_noop,
                refuter=ref, agent_family="otherfamily")
    found = json.loads((tmp_path / "set" / "agent" / "agent_findings_screen.json").read_text())
    assert len(found) == 1 and prov.calls == 1                     # still there, only marked
    r = found[0]["refuter"]
    assert r["contested"] and "same family" in r["model"] and "different definition" in r["notes"]
    md = Path(s["report"]).read_text()
    assert "**contested**" in md
    # a second run does not ask again
    run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=_screen([]), deep_step=_noop,
            refuter=ref, agent_family="otherfamily")
    assert prov.calls == 1


def test_hosted_refuter_leaves_tasks_pending(pdfs: list[Path], tmp_path: Path) -> None:
    from paperaudit.llm.tasks import Resolver, TaskStore

    ref = Resolver(mode="agent-hosted", store=TaskStore(tmp_path / "r"))
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=_screen([]), refuter=ref)
    assert "1 agent issues await an answer" in Path(s["report"]).read_text()
    todo = (tmp_path / "set" / "agent" / "AGENT_TODO.md").read_text()
    assert "## Refuter questions" in todo and "- refute-" not in todo  # tasks live elsewhere here
    tasks = list((tmp_path / "r" / "annotations" / "tasks").glob("*.json"))
    assert tasks and len(json.loads(tasks[0].read_text())["prompt_version"]) == 8


def test_group_synthesis_flags_recurrence_and_lists_negatives() -> None:
    from paperaudit.agent.group import GroupPaper, PaperMeta, group_section, synthesize
    from paperaudit.models import Anchor, Category, Finding

    def f(doc: str, det: str, i: int) -> Finding:
        return Finding(finding_id=f"F{doc}{i}", doc_id=doc, category=Category.numeric_inconsistency,
                       detector=det, observed="synthetic",
                       anchors=[Anchor(doc_id=doc, page=1, locator=f"Table {i}, row 'x', col 'y'")])

    gps = [GroupPaper("p1", "deep", [f("1", "recompute.derived.v1", 1)], PaperMeta(year=2021, author="A")),
           GroupPaper("p2", "deep", [f("2", "recompute.derived.v1", 1)], PaperMeta(year=2022, author="A")),
           GroupPaper("p3", "screen_found_nothing", [f("3", "recompute.derived.v1", 2),
                                                    f("3", "grim.v1", 1)], PaperMeta(year=2023, author="B")),
           GroupPaper("ctrl", "deep", [], PaperMeta(year=2022, relation="pi_control")),
           GroupPaper("solo", "not_screened", [f("5", "grim.v2", 1)])]
    syn = synthesize(gps)
    pats = {p.kind: p for p in syn["patterns"]}
    assert pats["recompute.derived"].candidate and pats["recompute.derived"].papers == ["p1", "p2", "p3"]
    assert not pats["grim"].candidate                              # two papers, one known person
    assert [g.name for g in syn["negatives"]] == ["ctrl"]
    md = "\n".join(group_section(syn, {"ctrl": "investigated in depth"}))
    assert "**candidate pattern**" in md and "- ctrl — investigated in depth; pi_control" in md
    assert "- 2022: p2 (1 open), ctrl (0 open)" in md


def test_group_section_summarises_shared_data() -> None:
    from paperaudit.agent.group import GroupPaper, PaperMeta, group_section, synthesize

    gps = [GroupPaper(n, "deep", [], PaperMeta(author=a), doc_id=f"D{n}")
           for n, a in (("p1", "A"), ("p2", "A"), ("p3", "B"), ("p4", None))]

    def m(x: str, y: str, cls: str) -> dict:
        return {"anchors": [{"doc_id": f"D{x}"}, {"doc_id": f"D{y}"}],
                "extra": {"reuse_class": cls}}

    syn = synthesize(gps, [m("p1", "p2", "P-candidate"), m("p1", "p3", "reporting_issue"),
                           m("p2", "p4", "legit_reuse")])
    cs = syn["cross"]
    assert cs["pairs"] == {"P-candidate": [("p1", "p2")], "reporting_issue": [("p1", "p3")]}
    assert cs["hubs"] == ["p1"] and cs["across_people"] == [("p1", "p3")]
    md = "\n".join(group_section(syn, {}))
    assert "### Shared data across papers" in md and "legit" not in md
    # papers in a suspect pair are not negative results; p4 (only disclosed reuse) is
    assert [g.name for g in syn["negatives"]] == ["p4"]


def test_insufficient_evidence_is_not_a_problem_kind() -> None:
    from paperaudit.agent.group import GroupPaper, group_section, synthesize
    from paperaudit.models import Anchor, Category, Finding, Status

    def f(doc: str) -> Finding:
        return Finding(finding_id=f"F{doc}", doc_id=doc, category=Category.other,
                       detector="consistency.text_vs_source.v1", observed="o",
                       status=Status.insufficient_evidence,
                       anchors=[Anchor(doc_id=doc, page=1, locator="text")])

    syn = synthesize([GroupPaper("p1", "deep", [f("1")]), GroupPaper("p2", "deep", [f("2")])])
    assert syn["patterns"] == [] and len(syn["negatives"]) == 2
    md = "\n".join(group_section(syn, {}))
    assert "1 check(s) could not be completed" in md


def test_refuter_reason_without_quote_is_kept_but_bad_quote_dropped() -> None:
    from paperaudit.llm.tasks import validate
    from paperaudit.models import Anchor, Category, Finding
    from paperaudit.review.triage import refute_task

    f = Finding(finding_id="F1", doc_id="D", category=Category.other, detector="x", observed="o",
                anchors=[Anchor(doc_id="D", page=1, locator="p.1")])
    ans, dropped = validate(refute_task(f, "excerpt"), {"contested": True, "reasons": [
        {"explanation": "no quote", "quote": ""},
        {"explanation": "made up", "quote": "this sentence is not in the source"}]}, "source text")
    assert [r.explanation for r in ans.reasons] == ["no quote"] and dropped == 1


def test_group_people_and_shared_identities() -> None:
    from paperaudit.agent.group import GroupPaper, PaperMeta, group_section, outcomes, synthesize
    from paperaudit.models import Anchor, Category, Finding

    def f(doc: str) -> Finding:
        return Finding(finding_id=f"F{doc}", doc_id=doc, category=Category.other,
                       detector="recompute.derived.v1", observed="o",
                       anchors=[Anchor(doc_id=doc, page=1, locator="Table 1, row 'x', col 'y'")])

    m5083, d40 = "material: alloy 5083", "distance: 40 km"
    gps = [GroupPaper("p1", "deep", [f("1")], PaperMeta(author="A", doi="d1"), facts={m5083}),
           GroupPaper("p2", "deep", [f("2")], PaperMeta(author="B"), facts={m5083, d40}),
           GroupPaper("p3", "screen_found_nothing", [], PaperMeta(author="B"), facts={d40}),
           GroupPaper("p4", "not_screened", [], PaperMeta(author="B"), facts={m5083})]
    syn = synthesize(gps)
    assert syn["concentration"] == [(m5083, ["p1", "p2"], ["p4"])]  # d40: one problem paper
    md = "\n".join(group_section(syn, {}))
    assert "| A | 1 | 1 |" in md and "| B | 3 | 1 |" in md
    assert f"- {m5083}: with problems p1, p2; without p4" in md
    oc = outcomes(syn, {g.name: g.status for g in gps}, {"p1", "p2"})
    assert [oc[n]["outcome"] for n in ("p1", "p3", "p4")] == [
        "issues", "nothing_found_screen", "baseline_only"]


def test_screen_out_of_steps_is_not_found_nothing(pdfs: list[Path], tmp_path: Path) -> None:
    def busy(system: str, user: str, schema: dict) -> dict:     # never says done
        return {"action": "call", "tool": "list_papers", "args": {}}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=busy)
    st = {d["paper"]: d["status"] for d in s["plan"]}
    assert st["other"] == "screen_incomplete"
    md = Path(s["report"]).read_text()
    assert ("| other | screen stopped early (step budget or model errors; incomplete, not clean; "
            "resumes on the next run) |") in md
    oc = json.loads((tmp_path / "set" / "agent" / "outcomes.json").read_text())
    assert oc["other"]["outcome"] == "incomplete"                   # never counts as clean
    # resumption: the incomplete screen is run again next time, and a finished one is done
    calls: list[str] = []

    def finishing(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        calls.append(paper)
        nxt = next_read(user, paper)
        if nxt:
            return nxt
        return {"action": "done"}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=finishing)
    assert set(calls) == {"seed", "reuse", "other"}
    calls.clear()
    run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=finishing)
    assert calls == []
    oc = json.loads((tmp_path / "set" / "agent" / "outcomes.json").read_text())
    assert oc["other"]["outcome"] == "nothing_found_screen"        # now really screened


def test_duplicate_screen_and_deep_issue_is_merged(pdfs: list[Path], tmp_path: Path) -> None:
    from paperaudit.agent.loop import PROMPT_VERSIONS

    issue = {"paper": "other", "title": "Method text", "claim": "Check the method section.",
             "quotes": [{"paper": "other", "page": 1, "text": "Synthetic study other"}]}
    told: set[str] = set()

    def stepper(kind: str) -> Any:
        def step(system: str, user: str, schema: dict) -> dict:
            paper = user.split("Paper under investigation: ")[1].split("\n")[0]
            if paper == "other" and (kind, paper) not in told:
                told.add((kind, paper))
                return {"action": "report", "issues": [issue]}
            return {"action": "done"}
        return step

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=stepper("screen"),
                deep_step=stepper("deep"))
    md = Path(s["report"]).read_text()
    assert "also found by the deep pass" in md
    found = json.loads((tmp_path / "set" / "agent" / "agent_findings_deep.json").read_text())
    assert found[0]["extra"]["prompt_version"] == PROMPT_VERSIONS["deep"]
    assert f"Prompts: deep `{PROMPT_VERSIONS['deep']}`" in md


def test_screen_that_reads_nothing_is_partial(pdfs: list[Path], tmp_path: Path) -> None:
    def lazy(system: str, user: str, schema: dict) -> dict:       # says done without reading
        return {"action": "done"}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=lazy)
    st = {d["paper"]: d["status"] for d in s["plan"]}
    assert st["other"] == "screen_partial"
    md = Path(s["report"]).read_text()
    assert ("| other | screen did not read every page (partial, not clean; resumes on the next "
            "run) | — | 0/1 pages") in md
    assert md.index("## Summary") < md.index("## What was compared")
    assert "1 P-candidate" in md or "reporting_issue" in md


def test_screen_that_reads_the_page_found_nothing(pdfs: list[Path], tmp_path: Path) -> None:
    seen: set[str] = set()

    def reader(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        seen.add(paper)
        nxt = next_read(user, paper)
        return nxt or {"action": "done"}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader)
    assert {d["paper"]: d["status"] for d in s["plan"]}["other"] == "screen_found_nothing"
    from paperaudit.agent.coverage import coverage
    from paperaudit.agent.tools import Toolbox

    inv = tmp_path / "set" / "agent"
    c = coverage(inv, Toolbox.open(inv), passes=("deep",))          # filter by pass
    assert c["other"]["pages_read"] == []


def test_hosted_screen_call_cannot_use_deep_tools(pdfs: list[Path], tmp_path: Path) -> None:
    from click.testing import CliRunner

    from paperaudit.cli import main

    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    inv = str(tmp_path / "set" / "agent")
    r = CliRunner().invoke(main, ["agent", "call", inv, "search_value", "--pass", "screen",
                                  "--args", '{"raw": "-31.427"}'])
    assert r.exit_code != 0 and "not available in a screening pass" in r.output
    ok = CliRunner().invoke(main, ["agent", "call", inv, "read_page", "--pass", "screen",
                                   "--args", '{"paper": "other", "page": 1}'])
    assert ok.exit_code == 0
    log = (tmp_path / "set" / "agent" / "agent_results.jsonl").read_text().splitlines()
    assert json.loads(log[-1])["pass"] == "screen"


def test_summary_reports_stop_rule_for_an_expansion(pdfs: list[Path], tmp_path: Path) -> None:
    case = tmp_path / "case"
    (case / "investigate").mkdir(parents=True)
    edges = case / "investigate" / "expansion_edge.jsonl"
    edges.write_text("\n".join(json.dumps({"to_doc": d, "outcome": "fetched"})
                               for d in ("10.5555/s1", "10.5555/s2")))
    seen: set[str] = set()

    def reader(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        if paper not in seen:
            seen.add(paper)
            return {"action": "call", "tool": "read_page", "args": {"paper": paper, "page": 1}}
        return {"action": "done"}

    s = run_set(pdfs, case / "work" / "set", seed=pdfs[0], screen_step=reader)
    md = Path(s["report"]).read_text()
    assert "- expansion: no stop rule met" in md                  # 2 papers < streak of 5
    # a set that did not come from an expansion says nothing about stopping
    s2 = run_set(pdfs, tmp_path / "plain" / "set", seed=pdfs[0])
    assert "expansion:" not in Path(s2["report"]).read_text()


def test_deep_done_without_reading_is_incomplete(pdfs: list[Path], tmp_path: Path) -> None:
    def reader(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        nxt = next_read(user, paper)
        if nxt:
            return nxt
        return {"action": "done"}

    def lazy(system: str, user: str, schema: dict) -> dict:
        return {"action": "done"}

    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader, deep_step=lazy)
    inv = tmp_path / "set" / "agent"
    assert not json.loads((inv / "deep_done.json").read_text())
    oc = json.loads((inv / "outcomes.json").read_text())
    assert oc["seed"]["outcome"] in {"incomplete", "issues"}
    assert all(v["outcome"] != "nothing_found_deep" for v in oc.values())
    md = Path(s["report"]).read_text()
    assert "deep investigation stopped early (incomplete; resumes on the next run)" in md


def test_finished_passes_go_stale_when_versions_change(pdfs: list[Path], tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    from paperaudit.agent import loop

    calls: list[str] = []

    def reader(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        calls.append(paper)
        nxt = next_read(user, paper)
        if nxt:
            return nxt
        return {"action": "done"}

    run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader)
    calls.clear()
    run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader)
    assert calls == []                                             # nothing changed: no rerun
    monkeypatch.setitem(loop.PROMPT_VERSIONS, "screen", "changed1")
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader)
    assert set(calls) == {"seed", "reuse", "other"}                # new prompt: all re-screened
    md = Path(s["report"]).read_text()
    assert "Re-run because a prompt, tool, rule or the paper's context changed" in md
    assert "screen:other" in md
    # an older list-format record is stale, not silently accepted
    inv = tmp_path / "set" / "agent"
    (inv / "screened.json").write_text(json.dumps(["seed", "reuse", "other"]))
    calls.clear()
    run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader)
    assert set(calls) == {"seed", "reuse", "other"}


def test_unanswered_understanding_tasks_are_reported(pdfs: list[Path], tmp_path: Path) -> None:
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    run_dir = tmp_path / "set" / "papers" / "other"
    tasks = run_dir / "annotations" / "tasks"
    tasks.mkdir(parents=True, exist_ok=True)
    (tasks / "table_reread-T1.json").write_text("{}")
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    md = Path(s["report"]).read_text()
    assert "Understanding tasks never answered" in md and "- other: 1 (table_reread-T1)" in md
    answers = run_dir / "annotations" / "answers"
    answers.mkdir(parents=True, exist_ok=True)
    (answers / "table_reread-T1.json").write_text("{}")
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    assert "Understanding tasks never answered" not in Path(s["report"]).read_text()


def test_relations_escalate_with_provenance(pdfs: list[Path], tmp_path: Path) -> None:
    import yaml

    case = tmp_path / "case"
    (case / "investigate").mkdir(parents=True)
    (case / "investigate" / "candidates.yaml").write_text(yaml.safe_dump({"candidates": [
        {"doi": "10.5555/s2", "year": 2022, "author": "Person B", "relation": "same_lineage",
         "found_by": "orcid", "tier": "high"},
        {"doi": "10.5555/s1", "year": 2021, "author": "Person C", "relation": "same_lineage",
         "found_by": "name", "tier": "unlikely"}]}))
    s = run_set(pdfs, case / "work" / "set", seed=pdfs[0], deep_all=True)
    st = {d["paper"]: d for d in s["plan"]}
    assert "related" in st["other"]["reasons"]              # same first author, ORCID
    assert "related" not in st["reuse"]["reasons"]          # attribution 'unlikely': no
    md = Path(s["report"]).read_text()
    assert "### Relations to the seed (with provenance)" in md
    assert "| other | same first author as the seed within 3 years (bibliographic metadata) | " \
           "same ORCID | high |" in md
    assert "| reuse |" in md and "name only | unlikely |" in md


def test_agent_recorded_identities_enter_group_facts(pdfs: list[Path], tmp_path: Path) -> None:
    from paperaudit.agent.identity import save
    from paperaudit.agent.orchestrate import stated_facts
    from paperaudit.agent.tools import Toolbox

    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    inv = tmp_path / "set" / "agent"
    save(inv, {"paper": "reuse", "item": "Table 1", "kind": "instrument", "value": "rig-7",
               "quote": "q", "label_source": "agent"})
    facts = stated_facts(Toolbox.open(inv), "reuse")
    assert "instrument: rig-7 (agent, quoted)" in facts
    assert not any("rig-7" in f for f in stated_facts(Toolbox.open(inv), "other"))


def _keys(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "set" / "agent" / "keys.json").read_text())


def test_generation_keys_follow_full_inputs(pdfs: list[Path], tmp_path: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    from paperaudit.agent import orchestrate

    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    k0 = _keys(tmp_path)
    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    assert _keys(tmp_path) == k0                                   # same inputs: same keys
    # a 26th baseline finding changes the key (no truncation)
    fpath = tmp_path / "set" / "papers" / "other" / "findings.json"
    real = orchestrate._load

    def with_extra(path: Path):  # type: ignore[no-untyped-def]
        data = real(path)
        if path == fpath:
            from paperaudit.models import Anchor, Category, Finding, Severity

            doc = json.loads((tmp_path / "set" / "agent" / "papers.json").read_text())[
                "other"]["doc_id"]
            data = (data or []) + [Finding(
                finding_id=f"F{i}", doc_id=doc, category=Category.other, detector=f"x{i}",
                observed="o", severity=Severity.minor,
                anchors=[Anchor(doc_id=doc, page=1, locator="text")]).model_dump(mode="json")
                for i in range(26)]
        return data
    monkeypatch.setattr(orchestrate, "_load", with_extra)
    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    assert _keys(tmp_path)["screen"]["other"] != k0["screen"]["other"]
    monkeypatch.setattr(orchestrate, "_load", real)
    # an added paper (no hit) changes the set manifest, so every key
    run_set(pdfs[:2], tmp_path / "set", seed=pdfs[0])
    assert _keys(tmp_path)["screen"]["seed"] != k0["screen"]["seed"]
    # a tool implementation change changes the keys
    monkeypatch.setattr(orchestrate, "_source_hash", lambda *m: "changed-impl")
    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    assert _keys(tmp_path)["deep"]["seed"] != k0["deep"]["seed"]


def test_old_reads_do_not_complete_a_new_generation(pdfs: list[Path], tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    from click.testing import CliRunner

    from paperaudit.agent import orchestrate
    from paperaudit.cli import main

    def reader(system: str, user: str, schema: dict) -> dict:
        paper = user.split("Paper under investigation: ")[1].split("\n")[0]
        nxt = next_read(user, paper)
        if nxt:
            return nxt
        if paper == "other" and "reported" not in user:
            return {"action": "report", "issues": [{
                "paper": "other", "title": "t", "claim": "c",
                "quotes": [{"paper": "other", "page": 1, "text": "Synthetic study other"}]}]}
        return {"action": "done"}

    run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=reader)
    inv = tmp_path / "set" / "agent"
    lead = json.loads((inv / "agent_findings_screen.json").read_text())
    assert lead
    # new generation (implementation changed), hosted: an empty 'done' without new reads fails
    monkeypatch.setattr(orchestrate, "_source_hash", lambda *m: "changed-impl")
    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    empty = tmp_path / "e.json"
    empty.write_text("[]")
    r = CliRunner().invoke(main, ["agent", "report", str(inv), str(empty), "--pass", "screen",
                                  "--paper", "other"])
    assert json.loads(r.output)["done"] is False
    # the earlier verified lead survives the new generation, so 'other' is never clean
    again = json.loads((inv / "agent_findings_screen.json").read_text())
    assert {f["finding_id"] for f in lead} <= {f["finding_id"] for f in again}
    oc = json.loads((inv / "outcomes.json").read_text())
    assert oc["other"]["outcome"] == "issues"


def test_load_meta_doi_is_authoritative(tmp_path: Path) -> None:
    from types import SimpleNamespace

    import yaml

    from paperaudit.agent.group import load_meta

    case = tmp_path / "c"
    (case / "investigate").mkdir(parents=True)

    def cands(order: list[dict]) -> None:
        (case / "investigate" / "candidates.yaml").write_text(yaml.safe_dump({"candidates": order}))

    a = {"doi": "10.5555/abc", "author": "A", "relation": "same_lineage", "found_by": "orcid",
         "tier": "high"}
    x = {"doi": "10.5555/xyz", "author": "B", "relation": "cites_seed", "found_by": "openalex",
         "tier": "check"}
    p = SimpleNamespace(name="abc-figure", doi="10.5555/XYZ")
    for order in ([a, x], [x, a]):                      # order-independent, exact DOI wins
        cands(order)
        m = load_meta(case, [p])["abc-figure"]
        assert (m.doi, m.author, m.tier) == ("10.5555/xyz", "B", "check")
    # known DOI with no candidate: no attribution, no suffix fallback
    cands([a])
    assert load_meta(case, [p])["abc-figure"].author is None
    # no DOI: unique whole-token suffix match is provisional
    q = SimpleNamespace(name="paper-abc", doi=None)
    m = load_meta(case, [q])["paper-abc"]
    assert m.author == "A" and m.tier == "provisional"
    # ambiguous or partial-token suffixes: no attribution
    cands([a, {**x, "doi": "10.5555/abc.2"}])
    assert load_meta(case, [SimpleNamespace(name="abc", doi=None)])["abc"].author == "A"
    assert load_meta(case, [SimpleNamespace(name="xabcx", doi=None)])["xabcx"].author is None


def test_library_and_ledger_contents_enter_the_key(pdfs: list[Path], tmp_path: Path) -> None:
    import sqlite3

    from paperaudit.agent.orchestrate import ledger_digest

    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    inv = tmp_path / "set" / "agent"
    si = tmp_path / "si.pdf"
    si.write_bytes(b"version one")
    (inv / "library.json").write_text(json.dumps({"si.pdf": str(si)}))
    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    k1 = _keys(tmp_path)
    si.write_bytes(b"version two")                       # same name, new content
    run_set(pdfs, tmp_path / "set", seed=pdfs[0])
    assert _keys(tmp_path)["screen"]["other"] != k1["screen"]["other"]
    # ledger content change (same PDF, tables.json, findings) changes the digest
    db = tmp_path / "set" / "papers" / "other" / "ledger.sqlite"
    before = ledger_digest(db)
    with sqlite3.connect(db) as c:
        c.execute('UPDATE "values" SET raw = raw || \'9\' WHERE rowid = (SELECT min(rowid) '
                  'FROM "values")')
    assert ledger_digest(db) != before


def test_corpus_json_mirrors_the_report(pdfs: list[Path], tmp_path: Path) -> None:
    s = run_set(pdfs, tmp_path / "set", seed=pdfs[0], screen_step=_screen([]))
    data = json.loads((tmp_path / "set" / "CORPUS.json").read_text())
    assert data["schema"] == "paperaudit.corpus/1"
    by = {p["paper"]: p for p in data["papers"]}
    assert set(by) == {"seed", "reuse", "other"}
    assert by["seed"]["status"] == {d["paper"]: d["status"] for d in s["plan"]}["seed"]
    assert data["cross_paper_matches"] and data["agent_issues"]
    assert all("verification_notes" in i for i in data["agent_issues"])
    assert "limitations" in data and "clean" not in json.dumps(data["papers"]).lower()
