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
        return "\n".join(L)

    def to_json(self) -> dict[str, Any]:
        return {"verification": [c.__dict__ | {"ok": c.ok} for c in self.verification],
                "routing": [{"kind": k, "expected_deep": e, "deep": g}
                            for k, e, g in self.routing]}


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
        ("tool result as evidence", "kept:major",
         {**base, "tool_results": [table["result_id"]], "proposed_severity": "major"}),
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


def run(out: Path, n_per_type: int = 2, seed: int = 0) -> AgentBenchResult:
    r = AgentBenchResult(verification(out / "verify"), routing(out / "route", n_per_type, seed))
    (out / "agent_bench.json").write_text(json.dumps(r.to_json(), indent=1), "utf-8")
    return r
