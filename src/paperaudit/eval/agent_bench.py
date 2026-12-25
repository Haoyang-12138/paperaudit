"""Benchmark for the agent layer (AGT-09 groundwork): deterministic, no model needed.

Two parts, each with known positives and known negatives:

* **verification** — a battery of agent issues against a synthetic paper with one real error:
  supported issues must be kept (with the right severity cap), and fabricated quotes, unknown or
  failed tool results, arithmetic that actually agrees, verdict language and unparsable values
  must be rejected. This measures the code that stands between an agent and the report.
* **routing** — synthetic two-paper sets with known reuse classes (``bench sets``): which
  second papers the escalation rules send to a deep investigation. Suspect reuse must escalate;
  disclosed reuse, one work's SI/versions and clean pairs must not.

It shows that the gate and the rules behave as designed. It says nothing about how well a real
model investigates; that needs real cases (AGT-09).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-37.000"])]   # Set C mean is -34.450: the error

# reuse kind → should the second paper be investigated in depth?
ROUTE = {"relabel": True, "reordered": True, "identity": True, "identity_core": True,
         "numbers": True, "curve_identity": True, "curve_shift": True,
         "curve_scaled": True,
         "disclosed": False, "shared_baseline": False, "curve_disclosed": False,
         "si_family": False, "version_family": False, "clean": False, "curve_clean": False}


@dataclass
class Case:
    name: str
    expect: str          # "kept:<severity>" | "rejected"
    got: str = ""

    @property
    def ok(self) -> bool:
        return self.got == self.expect


@dataclass
class AgentBenchResult:
    verification: list[Case] = field(default_factory=list)
    routing: list[tuple[str, bool, bool]] = field(default_factory=list)  # kind, expected, got
    group: list[Case] = field(default_factory=list)

    def summary(self) -> str:
        v_ok = sum(c.ok for c in self.verification)
        L = [f"verification: {v_ok}/{len(self.verification)} as expected"]
        L += [f"  {'ok ' if c.ok else 'BAD'} {c.name}: expected {c.expect}, got {c.got}"
              for c in self.verification]
        pos = [(k, g) for k, e, g in self.routing if e]
        neg = [(k, g) for k, e, g in self.routing if not e]
        L.append(f"routing: suspect reuse escalated {sum(g for _, g in pos)}/{len(pos)}; "
                 f"benign/clean escalated {sum(g for _, g in neg)}/{len(neg)} (should be 0)")
        bad = sorted({k for k, e, g in self.routing if e != g})
        if bad:
            L.append(f"  misrouted kinds: {', '.join(bad)}")
        if self.group:
            g_ok = sum(c.ok for c in self.group)
            L.append(f"group level: {g_ok}/{len(self.group)} as expected")
            L += [f"  BAD {c.name}: expected {c.expect}, got {c.got}"
                  for c in self.group if not c.ok]
        return "\n".join(L)

    def to_json(self) -> dict[str, Any]:
        return {"verification": [c.__dict__ | {"ok": c.ok} for c in self.verification],
                "routing": [{"kind": k, "expected_deep": e, "deep": g}
                            for k, e, g in self.routing],
                "group": [c.__dict__ | {"ok": c.ok} for c in self.group]}


def verification(out: Path) -> list[Case]:
    from ..agent.evidence import AgentIssue, verify
    from ..agent.tools import PaperHandle, Toolbox
    from ..pipeline import run_pdf
    from .inject import _write_pdf
    from .set_inject import FILLER_REFS, _paper

    out.mkdir(parents=True, exist_ok=True)
    pdf = out / "p.pdf"
    _write_pdf(pdf, _paper("Synthetic verification study", "10.5555/vbench", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, out / "p", evidence=False)
    tb = Toolbox({"p": PaperHandle.from_run("p", out / "p")}, out / "log.jsonl")
    table = tb.call("get_table", paper="p", table="Table 1")
    cell = {(c["row"], c["col"][:5]): c["value_id"] for c in table["cells"]}
    failed = tb.call("get_table", paper="p", table="Table 99")["result_id"]

    def num(stated: str, col: str) -> dict[str, Any]:
        return {"paper": "p", "expr": "(x + y) / 2", "stated": stated,
                "inputs": {"x": cell[("Baseline", col)], "y": cell[("Proposed", col)]}}

    quote = {"paper": "p", "page": 1, "text": "We measure rate savings on alloy 5083 plates."}
    base = {"paper": "p", "title": "t", "claim": "The value does not follow from the table."}
    cases: list[tuple[str, str, dict[str, Any]]] = [
        ("quote only, critical proposed", "kept:minor",
         {**base, "quotes": [quote], "proposed_severity": "critical"}),
        ("quote on another page than stated", "kept:minor",
         {**base, "quotes": [{**quote, "page": 3}]}),
        ("table read as evidence: access, a lead only", "kept:minor",
         {**base, "tool_results": [table["result_id"]], "proposed_severity": "major"}),
        ("page read as only evidence for a critical claim", "kept:minor",
         {**base, "tool_results": [tb.call("read_page", paper="p", page=1)["result_id"]],
          "proposed_severity": "critical"}),
        ("invented printed value on a correct row", "rejected",
         {**base, "numbers": [num("-25.500", "Set A")], "proposed_severity": "major"}),
        ("printed value id pointing at another cell", "rejected",
         {**base, "numbers": [{**num("-37.000", "Set C"),
                               "stated_value_id": cell[("Average", "Set A")]}]}),
        ("printed value that is also an operand", "rejected",
         {**base, "numbers": [{**num("-15.993", "Set C"),
                               "stated_value_id": cell[("Baseline", "Set C")]}]}),
        ("wrong mean bound to its ledger cell", "kept:major",
         {**base, "numbers": [{**num("-37.000", "Set C"),
                               "stated_value_id": cell[("Average", "Set C")]}],
          "proposed_severity": "major"}),
        ("wrong mean, recomputed by code", "kept:major",
         {**base, "numbers": [num("-37.000", "Set C")], "proposed_severity": "critical"}),
        ("fabricated quote", "rejected",
         {**base, "quotes": [{**quote, "text": "The authors admit the data were adjusted."}]}),
        ("unknown tool result id", "rejected", {**base, "tool_results": ["R-00000000"]}),
        ("failed tool call as evidence", "rejected", {**base, "tool_results": [failed]}),
        ("claimed error where the printed mean agrees", "rejected",
         {**base, "numbers": [num("-20.770", "Set A")]}),
        ("unknown value id in a number check", "rejected",
         {**base, "numbers": [{**num("-37.000", "Set C"), "inputs": {"x": "D-x:none"}}]}),
        ("accusatory wording", "rejected",
         {**base, "claim": "The table was fabricated.", "quotes": [quote]}),
        ("probability of misconduct", "rejected",
         {**base, "claim": "High probability of misconduct here.", "quotes": [quote]}),
        ("percentage verdict", "rejected",
         {**base, "claim": "This is 90% likely to be invented data.", "quotes": [quote]}),
        ("no evidence at all", "rejected", {**base}),
        ("statistics wording is not a verdict", "kept:minor",
         {**base, "claim": "The 95% confidence interval in the text is narrower than the "
                           "spread of the table values.", "quotes": [quote]}),
    ]
    results = []
    for name, expect, data in cases:
        f, _notes = verify(AgentIssue.model_validate(data), tb)
        results.append(Case(name, expect, "rejected" if f is None else f"kept:{f.severity.value}"))
    return results


def routing(out: Path, n_per_type: int = 2, seed: int = 0) -> list[tuple[str, bool, bool]]:
    from ..fingerprint.corpus import run_set
    from .set_inject import generate

    res = []
    for g in generate(out / "papers", n_per_type, seed, tuple(ROUTE)):
        d = Path(g["dir"])
        s = run_set([d / "a.pdf", d / "b.pdf"], d / "set", seed=d / "a.pdf", budget=10)
        st = {p["paper"]: p["status"] for p in s["plan"]}
        res.append((g["kind"], ROUTE[g["kind"]], st.get("b") == "deep"))
    return res


def _group_paper(path: Path, i: int, rng: Any, wrong: bool) -> None:
    from decimal import Decimal

    from .inject import _write_pdf
    from .set_inject import FILLER_REFS, MATERIALS, _paper, _row

    a, b = _row(rng), _row(rng)
    avg = [str((Decimal(x) + Decimal(y)) / 2) for x, y in zip(a, b, strict=True)]
    avg = [f"{Decimal(v):.3f}" for v in avg]
    if wrong:   # the mean of the last column is off by more than rounding
        avg[-1] = f"{Decimal(avg[-1]) - Decimal('2.555'):.3f}"
    _write_pdf(path, _paper(f"Synthetic group study {path.stem} number {i}",
                            f"10.5555/grp.{path.parent.name}.{i}", MATERIALS[i % 4],
                            [("Baseline", a), ("Proposed", b), ("Average", avg)], FILLER_REFS))


def _reader(system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
    """A stand-in screen without a model: reads page 1 and Table 1 (the synthetic papers have
    one of each), then reports nothing."""
    paper = user.split("Paper under investigation: ")[1].split("\n")[0]
    if "read_page(" not in user:
        return {"action": "call", "tool": "read_page", "args": {"paper": paper, "page": 1}}
    if "get_table(" not in user:
        return {"action": "call", "tool": "get_table", "args": {"paper": paper, "table": "Table 1"}}
    return {"action": "done"}


def group(out: Path, seed: int = 0) -> list[Case]:
    """Synthetic groups: a problem recurring in three papers must become a candidate pattern
    and the clean papers must be listed as negatives; one isolated problem, or a clean group,
    must produce no pattern."""
    import random

    from ..fingerprint.corpus import run_set

    rng = random.Random(seed)
    specs = {"recurring": [True, True, True, False, False],
             "isolated": [True, False, False, False],
             "clean": [False, False, False]}
    cases = []
    for name, wrong in specs.items():
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        pdfs = []
        for i, w in enumerate(wrong):
            p = d / f"p{i}.pdf"
            _group_paper(p, i, rng, w)
            pdfs.append(p)
        s = run_set(pdfs, d / "set", seed=pdfs[0], budget=10, screen_step=_reader)
        md = Path(s["report"]).read_text("utf-8")
        g = md.split("## Group level", 1)[1]
        has_pattern = "**candidate pattern**" in g
        neg = g.split("negative results)", 1)[1].split("How far", 1)[0]
        negs = sorted(ln[2:].split(" — ")[0] for ln in neg.splitlines()
                      if ln.startswith("- ") and ln != "- none")
        st = {p["paper"]: p["status"] for p in s["plan"]}
        want_neg = sorted(f"p{i}" for i, w in enumerate(wrong) if not w)
        cases += [
            Case(f"{name}: candidate pattern", str(name == "recurring"), str(has_pattern)),
            Case(f"{name}: negatives", ",".join(want_neg), ",".join(negs)),
            Case(f"{name}: investigated in depth (seed + papers with the error)",
                 ",".join(sorted({"p0"} | {f"p{i}" for i, w in enumerate(wrong) if w})),
                 ",".join(sorted(n for n, v in st.items() if v == "deep"))),
        ]
    return cases


def run(out: Path, n_per_type: int = 2, seed: int = 0) -> AgentBenchResult:
    r = AgentBenchResult(verification(out / "verify"), routing(out / "route", n_per_type, seed),
                         group(out / "group", seed))
    (out / "agent_bench.json").write_text(json.dumps(r.to_json(), indent=1), "utf-8")
    return r
