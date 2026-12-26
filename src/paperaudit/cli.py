"""Command-line interface.

In agent-hosted mode these commands are the tools an external coding agent calls.
"""

from __future__ import annotations

import json
from typing import Any

import click

from . import __version__
from .case import init_case
from .detectors import all_detectors
from .extract.numparse import find_numbers, parse_number
from .models import Finding


@click.group()
@click.version_option(__version__, prog_name="paperaudit")
def main() -> None:
    """paper-audit: evidence-first screening of scientific papers."""


@main.group()
def case() -> None:
    """Create and manage cases."""


@case.command("init")
@click.argument("case_id")
@click.option("--seed", help="DOI of the seed paper")
@click.option("--mode", type=click.Choice(["api", "agent-hosted"]), default="agent-hosted",
              show_default=True)
@click.option("--suspicion", default="", help="What made you suspicious (free text)")
@click.option("--root", default="cases", show_default=True, type=click.Path())
def case_init(case_id: str, seed: str | None, mode: str, suspicion: str, root: str) -> None:
    """Create a case directory with ledger, inbox and needs.md."""
    path = init_case(root, case_id, seed, mode, suspicion)
    click.echo(f"created {path}")


@main.command("parse-number")
@click.argument("text")
@click.option("--all", "find_all", is_flag=True, help="Find every number in TEXT")
def parse_number_cmd(text: str, find_all: bool) -> None:
    """Parse numbers the way the extractor does (useful for checking PDF text)."""
    items = find_numbers(text) if find_all else [parse_number(text)]
    out = []
    for n in items:
        iv = n.interval()
        out.append({
            "raw": n.raw, "value": None if n.value is None else str(n.value), "status": n.status,
            "unit": n.unit, "decimals": n.decimals, "sig_figs": n.sig_figs,
            "interval": None if iv is None else [str(x) for x in iv],
            "uncertainty": None if n.uncertainty is None else str(n.uncertainty),
            "notes": n.notes,
        })
    click.echo(json.dumps(out if find_all else out[0], ensure_ascii=False, indent=2))


@main.group()
def detectors() -> None:
    """Inspect registered detectors."""


@detectors.command("list")
def detectors_list() -> None:
    for det_id, cls in sorted(all_detectors().items()):
        click.echo(f"{cls.tier.value}  {det_id:32s} {cls.description}")


@main.command("schema")
@click.argument("name", type=click.Choice(["finding"]))
def schema(name: str) -> None:
    """Print a JSON schema (agent-hosted mode writes against these)."""
    click.echo(json.dumps(Finding.model_json_schema(), indent=2))


@main.group()
def bench() -> None:
    """Benchmarks against gold sets kept outside the repository."""


@bench.command("regression")
@click.argument("root", required=False, type=click.Path(exists=True, file_okay=False))
def bench_regression(root: str | None) -> None:
    """Score the private regression cases (PAPERAUDIT_PRIVATE_FIXTURES or ROOT)."""
    from pathlib import Path

    from .regression import evaluate

    rows = evaluate(Path(root) if root else None)
    if not rows:
        raise click.ClickException("no cases found (set PAPERAUDIT_PRIVATE_FIXTURES)")
    for r in rows:
        needs = [str(n) for n in r.get("needs") or []]  # type: ignore[attr-defined]
        mark = (("needs " + "+".join(needs)) if needs else "later") if r["ok"] is None \
            else "ok" if r["ok"] else "FAIL"
        click.echo(f"{mark:<5} {r['case']:<12} {r['kind']:<8} {r['id']:<14} {r['detector']} "
                   f"@ {r['locator']} ({r['milestone']})")
    scored = [r for r in rows if r["ok"] is not None]
    click.echo(f"{sum(bool(r['ok']) for r in scored)} / {len(scored)} scored expectations met; "
               f"{len(rows) - len(scored)} not scored (later milestone, or needs a set run / LLM)")


@bench.command("inject")
@click.option("--n", "n_per_type", default=20, show_default=True, help="papers per error type")
@click.option("--clean", "n_clean", default=40, show_default=True, help="clean papers")
@click.option("--seed", default=0, show_default=True)
@click.option("--hard", is_flag=True, help="narrow two-column tables, grouped headers, "
              "errors of a few units in the last place")
@click.option("--out", "out_dir", type=click.Path(file_okay=False), default="bench-inject")
def bench_inject(n_per_type: int, n_clean: int, seed: int, hard: bool, out_dir: str) -> None:
    """Synthetic papers with known injected errors: detection and false-positive rates."""
    from pathlib import Path

    from .eval.inject import run as run_inject

    r = run_inject(Path(out_dir), n_per_type, n_clean, seed, hard)
    click.echo(r.summary())
    for m in r.misses[:20]:
        click.echo(f"miss: {m}")
    for f in r.false_positives[:20]:
        click.echo(f"false positive: {f}")


@bench.command("realcurves")
@click.argument("pdfs", nargs=-1, required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--seed", default=0, show_default=True)
def bench_realcurves(pdfs: tuple[str, ...], seed: int) -> None:
    """Plant copied, rescaled and shifted copies of curves extracted from real PDFs (in memory,
    not in the PDFs) and count how many dup.curves catches."""
    from pathlib import Path

    from .eval.realcurves import report, run

    click.echo(report(run([Path(p) for p in pdfs], seed, progress=True)))


@bench.command("realtables")
@click.argument("pdfs", nargs=-1, type=click.Path(exists=True, dir_okay=False))
@click.option("--seed", default=0, show_default=True)
def bench_realtables(pdfs: tuple[str, ...], seed: int) -> None:
    """Plant errors in tables extracted from your own PDFs (not in the PDFs) and run the
    table detectors: duplicated rows and a wrong Average row, plus clean variants."""
    from pathlib import Path

    from .eval.realtables import report, run

    click.echo(report(run([Path(p) for p in pdfs], seed=seed)))


@bench.command("sets")
@click.option("--n", "n_per_type", default=4, show_default=True, help="groups per reuse type")
@click.option("--seed", default=0, show_default=True)
@click.option("--out", "out_dir", type=click.Path(file_okay=False), default="bench-sets")
@click.option("--hard", is_flag=True, help="two-column tables, identity only in running text")
def bench_sets(n_per_type: int, seed: int, out_dir: str, hard: bool) -> None:
    """Synthetic paper sets with injected cross-paper reuse: detection and reuse-class accuracy."""
    from pathlib import Path

    from .eval.set_inject import run as run_sets

    click.echo(run_sets(Path(out_dir), n_per_type, seed, hard=hard).summary())


@bench.command("agent")
@click.option("--n", "n_per_type", default=2, show_default=True, help="sets per reuse type")
@click.option("--seed", default=0, show_default=True)
@click.option("--out", "out_dir", type=click.Path(file_okay=False), default="bench-agent")
def bench_agent(n_per_type: int, seed: int, out_dir: str) -> None:
    """Agent layer without a model: evidence verification battery and escalation routing."""
    from pathlib import Path

    from .eval.agent_bench import run as run_agent

    click.echo(run_agent(Path(out_dir), n_per_type, seed).summary())


@bench.command("extract")
@click.argument("gold_dir", required=False, type=click.Path(exists=True, file_okay=False))
@click.option("--json", "as_json", is_flag=True, help="Full per-table results as JSON")
def bench_extract(gold_dir: str | None, as_json: bool) -> None:
    """Score table extraction against GOLD_DIR (or $PAPERAUDIT_GOLD)."""
    from .eval.extract_bench import run as run_bench

    result = run_bench(gold_dir)
    if as_json:
        click.echo(result.to_json())
        return
    for k, v in result.summary().items():
        click.echo(f"{k:20s} {v}")
    for t in result.tables:
        flag = "!" if t.confident_wrong else " "
        click.echo(f"{flag} {t.paper:>6s} {t.table:10s} {t.status:12s} "
                   f"shape gold {t.gold_shape} got {t.got_shape}  "
                   f"num {t.numeric_correct}/{t.numeric_total} unc {t.numeric_uncertain} "
                   f"wrong {t.confident_wrong}  text {t.text_exact}/{t.text_total}")
        for ex in t.wrong_examples:
            click.echo(f"      {ex}")


@case.command("run")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
def case_run(case_dir: str) -> None:
    """Audit the case's PDFs (sources/ and inbox/) in the case's LLM mode."""
    from .case import run_case

    state = run_case(case_dir)
    for doc in state["documents"]:
        click.echo(f"{doc['pdf']}: {doc['open_findings']} open findings -> {doc['report']}")
    if state["status"] == "no_documents":
        click.echo("no PDFs: put the paper in inbox/ (see needs.md)")
    elif state["status"] == "waiting_for_agent":
        click.echo(f"{len(state['pending_tasks'])} LLM task(s) waiting. Answer them with\n"
                   f"  paperaudit tasks list {case_dir}\n"
                   f"  paperaudit tasks show {case_dir} TASK_ID\n"
                   f"  paperaudit tasks submit {case_dir} TASK_ID answer.json\n"
                   f"then run `paperaudit case run {case_dir}` again.")
    else:
        click.echo("complete")


@main.group("set")
def paper_set() -> None:
    """A hand-picked set of papers compared with each other (author/group follow-up)."""


@paper_set.command("add")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("pdfs", nargs=-1, type=click.Path(exists=True))
def set_add(case_dir: str, pdfs: tuple[str, ...]) -> None:
    """Copy PDFs (or every PDF in a folder) into the case's corpus/."""
    import shutil
    from pathlib import Path

    dest = Path(case_dir) / "corpus"
    dest.mkdir(exist_ok=True)
    n = 0
    for p in map(Path, pdfs):
        for f in sorted(p.glob("*.pdf")) if p.is_dir() else [p]:
            shutil.copy2(f, dest / f.name)
            n += 1
    click.echo(f"{n} PDF(s) in {dest}")


def _agent_steps(agent_mode: str, inv: Any) -> tuple[Any, Any, Any, str | None]:
    """Screen step, deep step, refuter and model family for --agent api | hosted."""
    from pathlib import Path

    screen = deep = None
    family: str | None = "agent"   # hosted: the same agent may answer as refuter
    if agent_mode == "api":
        from .agent.loop import provider_step
        from .llm import ProviderError, get_provider

        try:
            prov = get_provider("proposer")
            log = Path(inv) / "llm_usage.jsonl"
            screen, deep, family = provider_step(get_provider("annotator"), log), \
                provider_step(prov, log), prov.name
        except ProviderError as e:
            raise click.ClickException(f"--agent api: {e}") from e
    refuter = _refuter("api" if agent_mode == "api" else "agent-hosted", inv)
    return screen, deep, refuter, family


@paper_set.command("run")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--baseline-matched-only", is_flag=True,
              help="Old behaviour: baseline detectors only on the seed and papers with a match.")
@click.option("--budget", default=5, show_default=True, help="deep investigations at most")
@click.option("--agent", "agent_mode", type=click.Choice(["hosted", "api"]), default="hosted",
              show_default=True, help="api: run screen and deep passes with the configured "
                                      "providers; hosted: write AGENT_TODO.md for Claude Code/Codex")
@click.option("--library", "library", type=click.Path(dir_okay=False), default=None,
              envvar="PAPERAUDIT_LIBRARY",
              help="library index (SQLite) of papers audited before: each paper is also "
                   "looked up there, and the set is added to it")
def set_run(case_dir: str, baseline_matched_only: bool, budget: int, agent_mode: str,
            library: str | None) -> None:
    """Two-tier investigation of corpus/ plus the case's main paper: baseline on every paper,
    agent screen, then deep agent investigation of the papers the escalation rules pick."""
    from pathlib import Path

    from .case import case_pdfs
    from .fingerprint.corpus import run_set

    d = Path(case_dir)
    pdfs = sorted((d / "corpus").glob("*.pdf"))
    main_pdfs = case_pdfs(d)[:1]
    screen, deep, refuter, family = _agent_steps(agent_mode, d / "work" / "set" / "agent")
    summary = run_set(main_pdfs + [p for p in pdfs if p.name not in {m.name for m in main_pdfs}],
                      d / "work" / "set", seed=main_pdfs[0] if main_pdfs else None,
                      deep_all=not baseline_matched_only, budget=budget, screen_step=screen,
                      deep_step=deep, refuter=refuter, agent_family=family,
                      library=Path(library) if library else None)
    click.echo(json.dumps(summary, indent=1))


@main.group()
def investigate() -> None:
    """Expand from the seed paper to its authors' other work, with human gates."""


def _http(case_dir: str) -> Any:
    import os
    from pathlib import Path

    from .acquire.http import HttpClient

    return HttpClient(Path(case_dir) / "logs" / "http",
                      mailto=os.environ.get("PAPERAUDIT_MAILTO"))


def _seed(case_dir: str, doi: str | None) -> str:
    from pathlib import Path

    import yaml

    seed = doi or yaml.safe_load((Path(case_dir) / "case.yaml").read_text("utf-8")).get("seed")
    if not seed:
        raise click.ClickException("no seed DOI: pass --doi or set seed: in case.yaml")
    return str(seed)


@investigate.command("authors")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--doi", default=None, help="seed DOI (default: seed in case.yaml)")
def inv_authors(case_dir: str, doi: str | None) -> None:
    """Step 1: list the seed's authors; confirm the ones to follow in authors.yaml."""
    from pathlib import Path

    from .investigate.expand import seed_work, write_authors

    path = write_authors(Path(case_dir), seed_work(_seed(case_dir, doi), _http(case_dir)))
    click.echo(f"wrote {path}: set confirmed: true for the authors to follow, then run "
               f"`paperaudit investigate candidates {case_dir}`")


@investigate.command("candidates")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--doi", default=None)
@click.option("--budget", default=15, show_default=True, help="max works to add")
@click.option("--reason", default=None,
              help="expand without an X1/X4 trigger; the reason is logged on every edge")
def inv_candidates(case_dir: str, doi: str | None, budget: int, reason: str | None) -> None:
    """Step 2: candidate works of the confirmed authors, ranked by relation to the seed.
    Needs a trigger (X1 A-level finding in the seed, X4 cross-document hit on a core result)."""
    from pathlib import Path

    from .investigate.expand import seed_work, write_candidates

    http = _http(case_dir)
    try:
        cands = write_candidates(Path(case_dir), seed_work(_seed(case_dir, doi), http), http,
                                 budget, reason)
    except ValueError as e:
        raise click.ClickException(str(e)) from e
    click.echo(f"{len(cands)} candidates in investigate/candidates.md; select in "
               f"candidates.yaml, then `paperaudit investigate fetch {case_dir}`")


@investigate.command("fetch")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
def inv_fetch(case_dir: str) -> None:
    """Step 3: get the selected works (open copies) into corpus/; log expansion edges."""
    import os
    from pathlib import Path

    from .investigate.expand import fetch_selected

    try:
        out = fetch_selected(Path(case_dir), _http(case_dir), os.environ.get("PAPERAUDIT_MAILTO"))
    except ValueError as e:
        raise click.ClickException(str(e)) from e
    click.echo(f"{len(out['fetched'])} fetched into corpus/, {len(out['missing'])} listed in "
               f"investigate/needs.md; then `paperaudit set run {case_dir}`")


@main.group()
def tasks() -> None:
    """LLM tasks for agent-hosted mode (the agent answers them)."""


@tasks.command("list")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
def tasks_list(case_dir: str) -> None:
    from .llm.tasks import TaskStore

    for t in TaskStore(case_dir).pending():
        click.echo(f"{t['id']}\t{t['kind']}\t{t['meta']}")


@tasks.command("show")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("task_id")
def tasks_show(case_dir: str, task_id: str) -> None:
    """Print the instructions, the paper excerpt and the JSON schema of the answer."""
    from pathlib import Path

    t = json.loads((Path(case_dir) / "annotations" / "tasks" / f"{task_id}.json")
                   .read_text("utf-8"))
    click.echo(f"{t['system']}\n\n{t['prompt']}\n\nANSWER SCHEMA:\n"
               f"{json.dumps(t['schema'], indent=1)}")


@tasks.command("submit")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("task_id")
@click.argument("answer", type=click.File("r", encoding="utf-8"))
def tasks_submit(case_dir: str, task_id: str, answer: Any) -> None:
    """Store an answer (JSON file, or - for stdin). It is validated on the next run."""
    from .llm.tasks import TaskError, TaskStore

    try:
        path = TaskStore(case_dir).submit(task_id, json.load(answer))
    except (TaskError, json.JSONDecodeError) as e:
        raise click.ClickException(str(e)) from e
    click.echo(f"saved {path}")


def _refuter(mode: str, out: Any) -> Any:
    """Refuter resolver: in api mode the 'refuter' role (another family if configured);
    None if no provider is available (the report then says the refuter did not run)."""
    from pathlib import Path

    from .llm import CachedProvider, ProviderError, get_provider
    from .llm.tasks import Resolver, TaskStore

    out = Path(out)
    if mode == "agent-hosted":
        return Resolver(mode=mode, store=TaskStore(out))
    try:
        prov = CachedProvider(get_provider("refuter"), out / "logs" / "llm_cache")
    except ProviderError as e:
        click.echo(f"refuter not run: {e}")
        return None
    return Resolver(mode="api", store=TaskStore(out), provider=prov)


@main.group()
def review() -> None:
    """Human triage of findings (decisions persist across runs)."""


@review.command("list")
@click.argument("out_dir", type=click.Path(exists=True, file_okay=False))
def review_list(out_dir: str) -> None:
    from pathlib import Path

    for f in json.loads((Path(out_dir) / "findings.json").read_text("utf-8")):
        if f["status"] in ("candidate", "insufficient_evidence", "confirmed_inconsistency"):
            dec = (f.get("human_review") or {}).get("decision") or "-"
            ref = "contested" if (f.get("refuter") or {}).get("contested") else ""
            click.echo(f"{f['finding_id']}\t{f['severity']}\t{dec}\t{ref}\t"
                       f"{f['observed'][:90]}")


@review.command("decide")
@click.argument("out_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("finding_id")
@click.argument("decision", type=click.Choice(["confirmed", "false_positive",
                                               "needs_raw_data", "note"]))
@click.option("--note", default="")
def review_decide(out_dir: str, finding_id: str, decision: str, note: str) -> None:
    """Record a decision; it is applied on the next run (or case run)."""
    from pathlib import Path

    from .review.triage import record_decision

    record_decision(Path(out_dir), finding_id, decision, note)
    click.echo("recorded; rerun to update the report")


WALK_KEYS = {"c": "confirmed", "f": "false_positive", "r": "needs_raw_data", "n": "note"}


@review.command("walk")
@click.argument("out_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--all", "show_all", is_flag=True, help="include findings already decided")
def review_walk(out_dir: str, show_all: bool) -> None:
    """Go through the open findings one by one: [c]onfirmed, [f]alse positive, needs [r]aw
    data, [n]ote, [s]kip, [q]uit. Decisions are recorded at once and applied on the next run."""
    from pathlib import Path

    from .review.triage import record_decision

    d = Path(out_dir)
    found = [f for f in json.loads((d / "findings.json").read_text("utf-8"))
             if f["status"] in ("candidate", "insufficient_evidence", "confirmed_inconsistency")
             and (show_all or not (f.get("human_review") or {}).get("decision"))]
    if not found:
        click.echo("no open findings to review")
        return
    done = 0
    for i, f in enumerate(found, 1):
        click.echo(f"\n[{i}/{len(found)}] {f['finding_id']}  {f['severity']}  {f['detector']}")
        click.echo(f"  observed: {f['observed']}")
        click.echo(f"  expected: {f.get('expected', '')}")
        for a in (f.get("anchors") or [])[:3]:
            page = f"p.{a['page']} " if a.get("page") else ""
            click.echo(f"  at: {page}{a.get('locator', '')}  {(a.get('verbatim') or '')[:100]}")
        for e in (f.get("evidence") or [])[:2]:
            click.echo(f"  evidence: {e}")
        if f.get("benign_explanations_tried"):
            click.echo(f"  benign readings tried: {'; '.join(f['benign_explanations_tried'])}")
        if f.get("missing"):
            click.echo(f"  still missing: {'; '.join(f['missing'])}")
        key = click.prompt("  decision [c/f/r/n/s/q]", type=click.Choice(
            ["c", "f", "r", "n", "s", "q"]), show_choices=False, default="s")
        if key == "q":
            break
        if key == "s":
            continue
        note = click.prompt("  note", default="", show_default=False) if key in ("n", "f", "r") \
            else ""
        record_decision(d, f["finding_id"], WALK_KEYS[key], note)
        done += 1
    click.echo(f"\n{done} decision(s) recorded; rerun to update the report")


@main.command("ui")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--port", default=8765, show_default=True)
def ui(case_dir: str, port: int) -> None:
    """Local web interface (127.0.0.1 only): findings review, author confirmation, candidates."""
    from pathlib import Path

    from .ui import serve

    serve(Path(case_dir), port)


@main.command("letter")
@click.argument("run_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--title", default=None)
def letter(run_dir: str, title: str | None) -> None:
    """Draft (never sent) a polite raw-data request from the open findings of a run."""
    import json
    from pathlib import Path

    from .synth.extras import data_request

    data = json.loads((Path(run_dir) / "findings.json").read_text("utf-8"))
    fs = data["findings"] if isinstance(data, dict) else data
    out = Path(run_dir) / "report" / "data_request_DRAFT.txt"
    out.write_text(data_request(fs, title), "utf-8")
    click.echo(f"wrote {out} (draft; review before sending)")


@main.command("ledger-csv")
@click.argument("run_dir", type=click.Path(exists=True, file_okay=False))
def ledger_csv(run_dir: str) -> None:
    """Export the run's ledger tables as CSV files (ledger_csv/)."""
    from pathlib import Path

    from .synth.extras import export_ledger_csv

    for p in export_ledger_csv(Path(run_dir) / "ledger.sqlite", Path(run_dir) / "ledger_csv"):
        click.echo(p)


@main.command("verify")
@click.argument("run_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("pdf", type=click.Path(exists=True, dir_okay=False))
def verify(run_dir: str, pdf: str) -> None:
    """Second-path check (OCR of the rendered region) of every open finding's cell anchors."""
    import json
    from pathlib import Path

    from .extract.verify import verify_region

    data = json.loads((Path(run_dir) / "findings.json").read_text("utf-8"))
    out = []
    for f in data["findings"] if isinstance(data, dict) else data:
        for a in f.get("anchors", []):
            if a.get("page") and a.get("bbox") and a.get("verbatim"):
                v = verify_region(pdf, a["page"], tuple(a["bbox"]), a["verbatim"])
                out.append({"finding": f.get("finding_id"), "raw": v.raw, "ocr": v.ocr,
                            "verdict": v.verdict})
                click.echo(f"{f.get('finding_id')}  {v.verdict:10s} pdf={v.raw!r} ocr={v.ocr!r}")
    (Path(run_dir) / "verify.json").write_text(json.dumps(out, indent=1), "utf-8")


@main.command("diff")
@click.argument("a", type=click.Path(exists=True, dir_okay=False))
@click.argument("b", type=click.Path(exists=True, dir_okay=False))
def diff(a: str, b: str) -> None:
    """Numbers present in one version of a paper but not the other (preprint vs published)."""
    from pathlib import Path

    from .acquire.versions import diff_versions

    d = diff_versions(Path(a), Path(b))
    click.echo(f"shared numbers: {d['shared']}")
    for side in ("only_a", "only_b"):
        click.echo(f"\n{side} ({len(d[side])}):")
        for it in d[side][:60]:
            click.echo(f"  {it['raw']:>12}  …{it['context']}…")


@main.command("costs")
@click.argument("run_dirs", nargs=-1, required=True, type=click.Path(exists=True))
def costs(run_dirs: tuple[str, ...]) -> None:
    """Per-detector cost and yield from audit logs and review decisions. Each argument is a
    run directory or a folder of runs."""
    from pathlib import Path

    from .eval.costs import advice, collect, expand, table
    from .llm import usage_summary

    runs = expand([Path(d) for d in run_dirs])
    stats = collect(runs)
    click.echo(f"{len(runs)} run(s)\n")
    click.echo(table(stats))
    hints = advice(stats)
    if hints:
        click.echo("\nNotes (fixed thresholds):")
        for h in hints:
            click.echo(f"  - {h}")
    for d in run_dirs:   # LLM calls: tokens and cost (only where prices are configured)
        for log in sorted(Path(d).rglob("llm_usage.jsonl")):
            click.echo(f"\nLLM usage ({log}):")
            for model, m in usage_summary(log).items():
                cost = "unknown (set PAPERAUDIT_PRICES)" if m["cost"] is None \
                    else f"{m['cost']:.4f}"
                click.echo(f"  {model}: {m['calls']} calls ({m['cached']} cached), "
                           f"{m['input_tokens']} in / {m['output_tokens']} out tokens, "
                           f"cost {cost}")


def _curve(run_dir: str, curve_id: str) -> list[tuple[float, float]]:
    import json
    from pathlib import Path

    for fig in json.loads((Path(run_dir) / "curves.json").read_text("utf-8")):
        for c in fig.get("curves", []):
            if c["id"] == curve_id and c.get("points"):
                return [(float(x), float(y)) for x, y in c["points"]]
    raise click.ClickException(f"no calibrated curve {curve_id!r} in {run_dir}/curves.json")


@main.command("refit")
@click.argument("run_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("curve_id")
@click.option("--model", type=click.Choice(["linear", "power", "exponential"]),
              default="power", show_default=True)
def refit_cmd(run_dir: str, curve_id: str, model: str) -> None:
    """Refit a digitised curve and show leave-one-out sensitivity of the slope/exponent."""
    from .analysis.series import refit, sensitivity

    pts = _curve(run_dir, curve_id)
    f = refit(pts, model)
    click.echo(f"{model}: params {f['params']} ± {f['stderr']} (n={f['n']}, "
               f"rms resid {f['rms_resid']:.3g})")
    for s in sensitivity(pts, model):
        click.echo(f"  drop x={s['dropped'][0]:.4g}: param {s['param']:.4g} "
                   f"(change {s['change']:+.3g})")


@main.command("external")
@click.argument("run_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("curve_id")
@click.argument("reference_yaml", type=click.Path(exists=True, dir_okay=False))
@click.option("--tol", default=0.1, show_default=True, help="relative tolerance")
def external_cmd(run_dir: str, curve_id: str, reference_yaml: str, tol: float) -> None:
    """Compare a paper's curve with independent reference points (x, y, source, quote).
    Consistent and inconsistent points are both listed."""
    from pathlib import Path

    import yaml

    from .analysis.series import compare_external

    ref = yaml.safe_load(Path(reference_yaml).read_text("utf-8"))["points"]
    for r in compare_external(_curve(run_dir, curve_id), ref, tol):
        click.echo(f"x={r['x']}: reference {r['y']} ({r.get('source')}), paper {r['paper']}, "
                   f"{r['verdict']}")


@main.command("pubpeer")
@click.argument("case_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("doi")
@click.option("--comments", type=int, required=True, help="number of comments you saw")
@click.option("--url", default=None, help="thread URL")
def pubpeer_cmd(case_dir: str, doi: str, comments: int, url: str | None) -> None:
    """Record a PubPeer thread you checked by hand (count and link only)."""
    from .acquire.pubpeer import record

    click.echo(record(case_dir, doi, comments, url))


@main.command("repo")
@click.argument("run_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("checkout", required=False)
@click.option("--url", default=None, help="repository URL named in the paper")
def repo_cmd(run_dir: str, checkout: str | None, url: str | None) -> None:
    """Static audit of the paper's code: test-set leakage, hard-coded results, seeds.
    Without CHECKOUT, records that the repository could not be accessed."""
    import json
    import sqlite3
    from pathlib import Path

    from .analysis.repo import audit_repo

    led = Path(run_dir) / "ledger.sqlite"
    raws: list[str] = []
    if led.exists():
        raws = [r[0] for r in sqlite3.connect(led).execute('SELECT DISTINCT raw FROM "values"')]
    found, cov = audit_repo(checkout, Path(run_dir).name, raws, url)
    out = Path(run_dir) / "repo_findings.json"
    out.write_text(json.dumps({"coverage": cov, "findings": [f.model_dump(mode="json")
                                                             for f in found]}, indent=1), "utf-8")
    click.echo(f"{len(found)} findings, coverage {cov} → {out}")


@main.group("evalset")
def evalset() -> None:
    """Evaluation sets: public corrections/retractions (EVA-02), blind runs (EVA-04)."""


@evalset.command("public")
@click.argument("out_yaml")
@click.option("--type", "update_type", default="correction", show_default=True)
@click.option("--rows", default=50, show_default=True)
@click.option("--query", default=None)
def evalset_public(out_yaml: str, update_type: str, rows: int, query: str | None) -> None:
    """Fetch openly licensed works with a public notice from Crossref (needs PAPERAUDIT_MAILTO).
    Fill in `reason` and `items` from each notice before scoring."""
    import os
    from pathlib import Path

    from .acquire.http import HttpClient
    from .eval.public_set import build, save

    http = HttpClient(Path(out_yaml).parent / ".http", mailto=os.environ.get("PAPERAUDIT_MAILTO"))
    entries = build(http, update_type, rows, query)
    save(entries, out_yaml)
    click.echo(f"{len(entries)} entries → {out_yaml}")


@evalset.command("blind")
@click.argument("manifest", type=click.Path(exists=True, dir_okay=False))
@click.argument("out_dir")
@click.option("--salt", required=True)
def evalset_blind(manifest: str, out_dir: str, salt: str) -> None:
    """Copy papers under opaque ids; the key goes to a separate file."""
    from .eval.independent import blind

    click.echo(blind(manifest, out_dir, salt))


@evalset.command("score")
@click.argument("runs_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("key", type=click.Path(exists=True, dir_okay=False))
def evalset_score(runs_dir: str, key: str) -> None:
    """Known-negative false positives, confirm rate, time per paper. No fraud-detection rate."""
    import json

    from .eval.independent import evaluate

    click.echo(json.dumps(evaluate(runs_dir, key), indent=1))


@main.group("agent")
def agent_group() -> None:
    """Agent-hosted investigation: Claude Code / Codex calls the tools and reports issues."""


@agent_group.command("init")
@click.argument("inv_dir")
@click.argument("runs", nargs=-1, required=True, type=click.Path(exists=True, file_okay=False))
@click.option("--library", type=click.Path(exists=True, file_okay=False), default=None,
              help="folder of further PDFs (group papers, SI) the agent may open")
def agent_init(inv_dir: str, runs: tuple[str, ...], library: str | None) -> None:
    """Open an investigation over one or more run directories (names = folder names)."""
    from pathlib import Path

    from .agent.tools import PaperHandle, Toolbox

    d = Path(inv_dir)
    d.mkdir(parents=True, exist_ok=True)
    papers = {Path(r).name: PaperHandle.from_run(Path(r).name, Path(r)) for r in runs}
    lib = {p.name: p.resolve() for p in sorted(Path(library).glob("*.pdf"))} if library else {}
    Toolbox(papers, d / "agent_log.jsonl", needs_path=d / "needs.md",
            library=lib).save(d / "papers.json")
    click.echo(f"investigation {d}: {', '.join(sorted(papers))}")


@agent_group.command("tools")
@click.option("--screen", is_flag=True, help="only the tools a screening pass may use")
def agent_tools(screen: bool) -> None:
    """Print the tools, the rules and their JSON schemas."""
    import json

    from .agent.loop import DEEP, SCREEN, SCREEN_TOOLS
    from .agent.tools import SPEC

    click.echo(SCREEN if screen else DEEP)
    click.echo(json.dumps([s for s in SPEC if not screen or s["name"] in SCREEN_TOOLS], indent=1))


@agent_group.command("call")
@click.argument("inv_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("tool")
@click.option("--args", "args_json", default="{}", help="tool arguments as JSON")
@click.option("--pass", "pass_kind", type=click.Choice(["screen", "deep"]), default=None,
              help="the pass this call belongs to (screen: only screening tools)")
def agent_call(inv_dir: str, tool: str, args_json: str, pass_kind: str | None) -> None:
    """Call one tool; prints its result with a result_id to cite as evidence."""
    import json
    from pathlib import Path

    from .agent.loop import SCREEN_TOOLS
    from .agent.tools import Toolbox

    if pass_kind == "screen" and tool not in SCREEN_TOOLS:
        raise click.ClickException(f"{tool} is not available in a screening pass")
    tb = Toolbox.open(Path(inv_dir))
    tb.pass_tag = pass_kind or ""
    click.echo(json.dumps(tb.call(tool, **json.loads(args_json)), indent=1, default=str))


@agent_group.command("replay")
@click.argument("inv_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--finding", "finding_id", default=None, help="only this finding")
@click.option("--full", is_flag=True, help="print tool results in full")
def agent_replay(inv_dir: str, finding_id: str | None, full: bool) -> None:
    """Trace every kept agent issue back to the tool calls behind it (full results are read from
    agent_results.jsonl; a missing call is reported, not skipped)."""
    from pathlib import Path

    from .agent.replay import replay

    text, missing = replay(Path(inv_dir), finding_id, width=10**9 if full else 600)
    click.echo(text)
    if missing:
        raise click.ClickException(f"{missing} cited tool results are missing from the log")


@agent_group.command("report")
@click.argument("inv_dir", type=click.Path(exists=True, file_okay=False))
@click.argument("issues_json", type=click.Path(exists=True, dir_okay=False))
@click.option("--pass", "pass_kind", type=click.Choice(["deep", "screen"]), default="deep")
@click.option("--paper", default=None, help="the paper this pass covered (recorded as done, "
                                            "even with no issues)")
def agent_report(inv_dir: str, issues_json: str, pass_kind: str, paper: str | None) -> None:
    """Submit issues (a JSON list of AgentIssue); each is verified by code and kept or rejected."""
    import json
    from pathlib import Path

    from .agent.evidence import AgentIssue, verify
    from .agent.loop import PROMPT_VERSIONS
    from .agent.tools import Toolbox

    d = Path(inv_dir)
    tb = Toolbox.open(d)
    by_doc = {h.doc_id: n for n, h in tb.papers.items()}
    kept, rejected = [], []
    for raw in json.loads(Path(issues_json).read_text("utf-8")):
        f, notes = verify(AgentIssue.model_validate(raw), tb)
        if f is None:
            rejected.append({"title": raw.get("title"), "paper": raw.get("paper"),
                             "reasons": notes})
        else:
            f.extra["pass"] = pass_kind
            f.extra["prompt_version"] = PROMPT_VERSIONS[pass_kind]   # the prompt it was given
            kept.append(f.model_dump(mode="json"))
    out = d / f"agent_findings_{pass_kind}.json"
    prev = json.loads(out.read_text("utf-8")) if out.exists() else []
    out.write_text(json.dumps(prev + kept, indent=1), "utf-8")
    from .agent.orchestrate import log_outcome_events

    for r in rejected:   # ORC-02: rejections and caps go to the audit log
        log_outcome_events(d, r["paper"], [{"issue": {"title": r["title"]},
                                            "reasons": r["reasons"]}], [])
    for k in kept:
        log_outcome_events(d, by_doc.get(k["doc_id"], "?"), [], [k])
    complete_note = ""
    if paper:
        from .agent.coverage import pass_complete

        ok, why = pass_complete(d, tb, pass_kind, paper)
        if not ok:   # the same completion gate as API passes: not done, stays schedulable
            complete_note = f"{pass_kind} of {paper} not marked done: {why}"
            paper = None
    if paper:
        sp = d / ("screened.json" if pass_kind == "screen" else "deep_done.json")
        done = json.loads(sp.read_text("utf-8")) if sp.exists() else {}
        if isinstance(done, list):
            done = {n: "" for n in done}
        kp = d / "keys.json"
        key = json.loads(kp.read_text("utf-8"))[pass_kind].get(paper, "") if kp.exists() else ""
        done[paper] = key   # the version this pass was done under (see agent/keys.json)
        sp.write_text(json.dumps(done, indent=1), "utf-8")
    click.echo(json.dumps({"kept": [k["finding_id"] for k in kept], "rejected": rejected,
                           "done": bool(paper), "not_done": complete_note or None}, indent=1))


@main.command("export")
@click.argument("run_dirs", nargs=-1, required=True, type=click.Path(exists=True))
@click.option("--out", "dest", required=True, type=click.Path(), help="zip file to write")
def export(run_dirs: tuple[str, ...], dest: str) -> None:
    """Evidence package: audit outputs of one or more run directories, sha256 manifest, notice."""
    from pathlib import Path

    from .synth.export import export_package, verify_package

    p = export_package([Path(d) for d in run_dirs], Path(dest))
    bad = verify_package(p)
    click.echo(f"wrote {p} ({'manifest verified' if not bad else f'MISMATCH: {bad}'})")


@main.command("run")
@click.argument("pdf", type=click.Path(exists=True, dir_okay=False))
@click.option("--out", "out_dir", type=click.Path(file_okay=False), default=None,
              help="output directory (default: audit-<pdf stem>)")
@click.option("--doc-id", default=None, help="document id (default: from the sha256)")
@click.option("--dpi", default=150, show_default=True, help="resolution of evidence crops")
@click.option("--no-evidence", is_flag=True, help="skip rendering evidence crops")
@click.option("--json", "as_json", is_flag=True, help="print a JSON summary")
@click.option("--llm", type=click.Choice(["off", "api", "agent-hosted"]), default="off",
              show_default=True, help="LLM layer: claims and table labels")
@click.option("--agent", "agent_mode", type=click.Choice(["hosted", "api", "off"]),
              default="hosted", show_default=True,
              help="agent investigation of the paper (same two tiers as `set run`): hosted "
                   "writes agent/AGENT_TODO.md for Claude Code/Codex; api runs the passes with "
                   "the configured providers; off runs only the deterministic baseline")
@click.option("--library", type=click.Path(exists=True, file_okay=False), default=None,
              help="folder of further PDFs (SI, the group's papers) the agent may open")
@click.option("--strict-doi", is_flag=True,
              help="fail (exit 1) if the report cites a DOI found neither in the paper nor in "
                   "fetched metadata (also PAPERAUDIT_STRICT_DOI=1)")
def run(pdf: str, out_dir: str | None, doc_id: str | None, dpi: int, no_evidence: bool,
        as_json: bool, llm: str, agent_mode: str, library: str | None,
        strict_doi: bool = False) -> None:
    """Audit one PDF: the deterministic baseline (tables, curves, detectors, REPORT.md) and,
    unless --agent off, the agent investigation (screen → escalation → deep → refuter)."""
    from pathlib import Path

    from .llm.tasks import Resolver, TaskStore
    from .pipeline import run_pdf

    out = Path(out_dir) if out_dir else Path(f"audit-{Path(pdf).stem}")
    resolver = None
    if llm != "off":
        provider: Any = None
        if llm == "api":
            from .llm import CachedProvider, get_provider
            provider = CachedProvider(get_provider("annotator"), out / "logs" / "llm_cache")
        resolver = Resolver(mode=llm, store=TaskStore(out), provider=provider)
    refuter = _refuter(llm, out) if llm != "off" else None
    import os

    from .pipeline import UnverifiedDOIError

    if strict_doi:
        os.environ["PAPERAUDIT_STRICT_DOI"] = "1"
    try:
        res = run_pdf(pdf, out, doc_id=doc_id, dpi=dpi, evidence=not no_evidence,
                      resolver=resolver, refuter=refuter)
    except UnverifiedDOIError as e:
        raise click.ClickException(str(e)) from e
    if res.understanding.pending:
        click.echo(f"{res.understanding.pending} LLM task(s) written to {out}/annotations/tasks;"
                   f" answer with `paperaudit tasks submit {out} ID FILE` and rerun")
    agent: dict[str, Any] | None = None
    if agent_mode != "off":
        from .fingerprint.corpus import run_set

        screen, deep, ref, family = _agent_steps(agent_mode, out / "agent" / "agent")
        sres = run_set([Path(pdf)], out / "agent", seed=Path(pdf), screen_step=screen,
                       deep_step=deep, refuter=ref, agent_family=family)
        if library:
            from .agent.tools import Toolbox

            tb = Toolbox.open(out / "agent" / "agent")
            tb.library = {p.name: p.resolve() for p in sorted(Path(library).glob("*.pdf"))}
            tb.save(out / "agent" / "agent" / "papers.json")
        agent = {"mode": agent_mode, "plan": sres["plan"], "report": sres["report"],
                 "todo": str(out / "agent" / "agent" / "AGENT_TODO.md")}
    summary = {
        "doc_id": res.doc_id,
        "agent": agent,
        "tables": len(res.tables),
        "values": len(res.values),
        "open_findings": len(res.open_findings),
        "findings": len(res.findings),
        "runs": {r.detector_id: {"result": r.result.value, "n_tested": r.n_tested,
                                 "n_candidates": r.n_candidates} for r in res.runs},
        "report": str(res.report),
    }
    if as_json:
        click.echo(json.dumps(summary, indent=1))
        return
    click.echo(f"{res.pdf.name}: {len(res.tables)} tables, {len(res.values)} values, "
               f"{len(res.open_findings)} open findings")
    for r in res.runs:
        click.echo(f"  {r.detector_id:<28} {r.result.value:<22} tested={r.n_tested:<4} "
                   f"candidates={r.n_candidates}")
    click.echo(f"report: {res.report}")
    if agent:
        click.echo(f"agent ({agent_mode}): plan in {agent['report']}"
                   + (f"; work for the agent in {agent['todo']}" if agent_mode == "hosted"
                      else ""))


if __name__ == "__main__":
    main()
