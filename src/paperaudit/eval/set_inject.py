"""Synthetic paper-set benchmark for the cross-paper module (FP-01..05).

Each group is two synthetic papers by one fictional lab. Every paper has an abstract, an
Introduction, a results table, a sentence citing the table, a Conclusions section and
references. One kind of reuse is injected per group, or none:

* ``relabel``      — B prints A's row under another method label, A not cited
                     → expected P-candidate (identity differs by label);
* ``identity``     — B prints A's row under the same label but states another material,
                     and cites A → expected P-candidate (citing does not make it legitimate);
* ``identity_core``— as ``identity``, and B's abstract quotes the reused value
                     → expected P-strong;
* ``disclosed``    — B reuses A's row with the same label and material and cites A
                     → expected legit_reuse (negative control: must not become P);
* ``clean``        — no shared data → expected no cross-paper match.

Scores: per type, how often the match was found and how often its reuse class was right.
Everything is synthetic and seeded. Needs reportlab (dev extra).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .inject import _write_pdf

TYPES = ("relabel", "identity", "identity_core", "disclosed", "clean")
EXPECTED = {"relabel": "P-candidate", "identity": "P-candidate", "identity_core": "P-strong",
            "disclosed": "legit_reuse", "clean": None}
MATERIALS = ["alloy 5083", "alloy 6061", "alloy 7075", "alloy 2024"]
FILL = "Synthetic text for testing; it describes no real experiment or laboratory."


def _row(rng: random.Random) -> list[str]:
    return [f"{rng.uniform(-60, -5):.3f}" for _ in range(3)]


def _paper(title: str, doi: str, material: str, rows: list[tuple[str, list[str]]],
           refs: list[str], abstract_extra: str = "") -> list[tuple[Any, ...]]:
    ops: list[tuple[Any, ...]] = [
        ("text", 56, 50, title), ("text", 56, 62, f"doi:{doi}"),
        ("text", 56, 80, f"Abstract. We measure rate savings on {material} plates.{abstract_extra}"),
        ("text", 56, 94, FILL),
        ("text", 56, 116, "1. Introduction"),
        ("text", 56, 130, FILL), ("text", 56, 144, FILL),
        ("text", 56, 166, f"Table 1. Rate savings measured on {material} plates (%)."),
        ("line", 56, 174, 400, 174),
        ("text", 56, 188, "Method"), ("text", 160, 188, "Set A (%)"),
        ("text", 240, 188, "Set B (%)"), ("text", 320, 188, "Set C (%)"),
        ("line", 56, 194, 400, 194)]
    y = 208
    for label, vals in rows:
        ops += [("text", 56, y, label)] + [("text", 160 + 80 * i, y, v)
                                           for i, v in enumerate(vals)]
        y += 14
    ops += [("line", 56, y - 6, 400, y - 6),
            ("text", 56, y + 20, f"Table 1 lists the savings we measured on {material} plates."),
            ("text", 56, y + 34, FILL),
            ("text", 56, y + 56, "5. Conclusions"),
            ("text", 56, y + 70, "The proposed method gives the largest savings in this study."),
            ("text", 56, y + 92, "References")]
    for i, r in enumerate(refs, 1):
        ops.append(("text", 56, y + 92 + 14 * i, f"[{i}] {r}"))
    return ops


FILLER_REFS = ["Z. Synth, Filler synthetic work one, J. Synth. 2018.",
               "Y. Synth, Filler synthetic work two, J. Synth. 2019."]


def generate(out: Path, n_per_type: int = 4, seed: int = 0) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    groups = []
    for kind in TYPES:
        for i in range(n_per_type):
            gid = f"{kind}-{i:02d}"
            d = out / gid
            d.mkdir(parents=True, exist_ok=True)
            mat_a, mat_b = rng.sample(MATERIALS, 2)
            reused = _row(rng)
            doi_a, doi_b = f"10.5555/set.{gid}.a", f"10.5555/set.{gid}.b"
            title_a = f"Synthetic coding study {gid} part one"
            rows_a = [("Baseline", _row(rng)), ("Proposed", reused)]
            cite_a = f"A. Synth, {title_a}, J. Synth. 2024. doi:{doi_a}"
            refs_b = list(FILLER_REFS)
            label_b, material_b, extra = "Proposed", mat_a, ""
            if kind == "relabel":
                label_b = "Variant X"
            elif kind == "identity":
                material_b, refs_b = mat_b, [*FILLER_REFS, cite_a]
            elif kind == "identity_core":
                material_b, refs_b = mat_b, [*FILLER_REFS, cite_a]
                extra = f" The best saving is {reused[2]} %."
            elif kind == "disclosed":
                refs_b = [*FILLER_REFS, cite_a]
            rows_b = ([("Baseline", _row(rng)), (label_b, reused)] if kind != "clean"
                      else [("Baseline", _row(rng)), ("Proposed", _row(rng))])
            _write_pdf(d / "a.pdf", _paper(title_a, doi_a, mat_a, rows_a, FILLER_REFS))
            _write_pdf(d / "b.pdf", _paper(f"Synthetic coding study {gid} part two", doi_b,
                                           material_b, rows_b, refs_b, extra))
            groups.append({"id": gid, "kind": kind, "dir": str(d),
                           "expected": EXPECTED[kind]})
    return groups


@dataclass
class SetBenchResult:
    found: dict[str, int] = field(default_factory=dict)
    right_class: dict[str, int] = field(default_factory=dict)
    total: dict[str, int] = field(default_factory=dict)
    details: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"{'type':<14} found / n   right class / n   expected"]
        for k in TYPES:
            n = self.total.get(k, 0)
            lines.append(f"{k:<14} {self.found.get(k, 0):>3} / {n:<6}"
                         f"{self.right_class.get(k, 0):>5} / {n:<9}{EXPECTED[k]}")
        return "\n".join(lines)


def run(out_dir: Path, n_per_type: int = 4, seed: int = 0) -> SetBenchResult:
    from ..fingerprint.corpus import run_set

    out_dir.mkdir(parents=True, exist_ok=True)
    res = SetBenchResult()
    for g in generate(out_dir / "papers", n_per_type, seed):
        d = Path(g["dir"])
        run_set([d / "a.pdf", d / "b.pdf"], d / "set")
        findings = json.loads((d / "set" / "findings.json").read_text("utf-8"))
        rows = [f for f in findings if f["detector"] == "fingerprint.table_rows.v1"]
        classes = [f["extra"].get("reuse_class") for f in rows]
        kind = g["kind"]
        res.total[kind] = res.total.get(kind, 0) + 1
        if kind == "clean":
            ok_found = not findings
            ok_class = not findings
        else:
            ok_found = bool(rows)
            ok_class = g["expected"] in classes
        res.found[kind] = res.found.get(kind, 0) + int(ok_found)
        res.right_class[kind] = res.right_class.get(kind, 0) + int(ok_class)
        res.details.append({"group": g["id"], "kind": kind, "expected": g["expected"],
                            "classes": classes, "n_findings": len(findings)})
    (out_dir / "set_bench.json").write_text(json.dumps(res.details, indent=1), "utf-8")
    return res
