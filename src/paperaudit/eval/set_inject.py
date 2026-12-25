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

TABLE_TYPES = ("relabel", "reordered", "identity", "identity_core", "disclosed", "shared_baseline",
               "numbers", "clean",
               "si_family", "version_family")
CURVE_TYPES = ("curve_identity", "curve_shift", "curve_scaled", "curve_disclosed", "curve_clean")
TYPES = TABLE_TYPES + CURVE_TYPES
EXPECTED = {"relabel": "P-candidate", "reordered": "P-candidate", "identity": "P-candidate", "identity_core": "P-strong",
            "disclosed": "legit_reuse", "shared_baseline": "legit_reuse", "numbers": "undetermined", "clean": None,
            "si_family": "same_work", "version_family": "same_work",
            "curve_identity": "P-candidate", "curve_shift": "P-candidate",
            "curve_scaled": "P-candidate",
            "curve_disclosed": "legit_reuse", "curve_clean": None}
LENGTHS = [40, 120, 250, 480]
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


SHORT_FILL = "Synthetic text; no real experiment."


def _paper_hard(title: str, doi: str, material: str, rows: list[tuple[str, list[str]]],
                refs: list[str], abstract_extra: str = "") -> list[tuple[Any, ...]]:
    """Two-column page: the table sits in the left column beside running prose, its caption
    does not name the material, and the only sentence stating it is in the right column and
    broken across two lines."""
    L, R = 56, 310
    ops: list[tuple[Any, ...]] = [
        ("text", L, 50, title), ("text", L, 62, f"doi:{doi}"),
        ("text", L, 80, f"Abstract. We measure rate savings.{abstract_extra}"),
        ("text", L, 104, "1. Introduction")]
    ops += [("text", L, 118 + 12 * i, SHORT_FILL) for i in range(3)]
    ops += [("text", L, 162, "Table 1. Rate savings (%)."), ("line", L, 168, 290, 168),
            ("text", L, 180, "Method"), ("text", L + 80, 180, "A (%)"),
            ("text", L + 135, 180, "B (%)"), ("text", L + 190, 180, "C (%)"),
            ("line", L, 185, 290, 185)]
    y = 198
    for label, vals in rows:
        ops += [("text", L, y, label[:14])] + [("text", L + 80 + 55 * i, y, v)
                                               for i, v in enumerate(vals)]
        y += 12
    ops.append(("line", L, y - 6, 290, y - 6))
    ops += [("text", L, y + 12 + 12 * i, SHORT_FILL) for i in range(4)]
    right = [SHORT_FILL, SHORT_FILL, "All measurements in Table 1 were taken on",
             f"{material} plates under the same conditions.", SHORT_FILL, SHORT_FILL,
             "5. Conclusions", "The proposed method gives the largest savings.", "References"]
    right += [f"[{i}] {r}"[:46] for i, r in enumerate(refs, 1)]
    ops += [("text", R, 118 + 12 * i, t) for i, t in enumerate(right)]
    return ops


FILLER_REFS = ["Z. Synth, Filler synthetic work one, J. Synth. 2018.",
               "Y. Synth, Filler synthetic work two, J. Synth. 2019."]


def _walk(rng: random.Random, n: int = 80) -> list[float]:
    y, out = 0.0, []
    for _ in range(n):
        y += rng.gauss(0, 1)
        out.append(round(y, 4))
    return out


def _figure_paper(path: Path, title: str, doi: str, km: int, xs: list[float],
                  ys: list[float], refs: list[str], caption_extra: str = "") -> None:
    """One A4 page drawn with matplotlib: text, a vector line plot, its caption, a sentence
    citing it (the only place the link length is stated), conclusions and references."""
    import matplotlib

    matplotlib.use("pdf")
    matplotlib.rcParams["pdf.fonttype"] = 42
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(8.27, 11.69))
    lines = [(0.95, title, 11), (0.93, f"doi:{doi}", 8),
             (0.90, "Abstract. We report the frequency stability of a fibre link.", 8),
             (0.88, FILL, 8), (0.85, "1. Introduction", 9), (0.83, FILL, 8),
             (0.81, FILL, 8)]
    ax = fig.add_axes((0.15, 0.50, 0.7, 0.25))
    ax.plot(xs, ys, "-", color="C0", lw=1)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Phase (ps)")
    lines += [(0.44, f"Fig. 1. Phase of the transferred signal.{caption_extra}", 8),
              (0.40, f"Fig. 1 shows the phase measured over {km} km of fibre during one day.",
               8),
              (0.38, FILL, 8), (0.35, "5. Conclusions", 9),
              (0.33, "The link is stable over the whole measurement.", 8),
              (0.30, "References", 9)]
    lines += [(0.28 - 0.02 * i, f"[{i + 1}] {r}", 8) for i, r in enumerate(refs)]
    for y, t, size in lines:
        fig.text(0.08, y, t, fontsize=size)
    fig.savefig(path)
    plt.close(fig)


def _curve_group(d: Path, gid: str, kind: str, rng: random.Random) -> None:
    km_a, km_b = rng.sample(LENGTHS, 2)
    xs = [float(i) for i in range(80)]
    ys = _walk(rng)
    doi_a, doi_b = f"10.5555/set.{gid}.a", f"10.5555/set.{gid}.b"
    title_a = f"Synthetic link study {gid} part one"
    cite_a = f"A. Synth, {title_a}, J. Synth. 2024. doi:{doi_a}"
    _figure_paper(d / "a.pdf", title_a, doi_a, km_a, xs, ys, FILLER_REFS)
    refs_b, km, cap, xb, yb = list(FILLER_REFS), km_b, "", xs, ys
    if kind == "curve_shift":
        cut = 6
        xb = [x + 300.0 for x in xs[cut:]]
        yb = [y + 7.5 for y in ys[:-cut]]
    elif kind == "curve_scaled":          # the same noisy record, rescaled and offset
        yb = [2.5 * y + 1.0 for y in ys]
    elif kind == "curve_disclosed":
        refs_b, km, cap = [*FILLER_REFS, cite_a], km_a, " Data adapted from [3]."
    elif kind == "curve_clean":
        yb = _walk(rng)
    _figure_paper(d / "b.pdf", f"Synthetic link study {gid} part two", doi_b, km, xb, yb,
                  refs_b, cap)


def generate(out: Path, n_per_type: int = 4, seed: int = 0,
             types: tuple[str, ...] = TYPES, hard: bool = False) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    layout = _paper_hard if hard else _paper
    groups = []
    for kind in types:
        if kind in CURVE_TYPES:
            for i in range(n_per_type):
                gid = f"{kind}-{i:02d}"
                d = out / gid
                d.mkdir(parents=True, exist_ok=True)
                _curve_group(d, gid, kind, rng)
                groups.append({"id": gid, "kind": kind, "dir": str(d),
                               "expected": EXPECTED[kind]})
            continue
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
            refs_a = list(FILLER_REFS)
            label_b, material_b, extra = "Proposed", mat_a, ""
            if kind in ("relabel", "reordered"):
                label_b = "Variant X"
            elif kind == "identity":
                material_b, refs_b = mat_b, [*FILLER_REFS, cite_a]
            elif kind == "identity_core":
                material_b, refs_b = mat_b, [*FILLER_REFS, cite_a]
                extra = f" The best saving is {reused[2]} %."
            elif kind == "disclosed":
                refs_b = [*FILLER_REFS, cite_a]
            if kind == "shared_baseline":
                # both copy one published baseline and cite it (under different numbers)
                third = "C. Third, A published synthetic baseline method, J. Synth. 2020."
                base_vals = _row(rng)
                rows_a = [("Method Z [3]", base_vals), ("Proposed", reused)]
                refs_a = [*FILLER_REFS, third]
                rows_b = [("Method Z [1]", base_vals), ("Proposed", _row(rng))]
                refs_b = [third, *FILLER_REFS]
            elif kind == "numbers":
                # A's values scattered over B's rows: no whole row matches, numbers do
                base_a = rows_a[0][1]
                rows_b = [("Run 1", [reused[0], *_row(rng)[:2]]),
                          ("Run 2", [_row(rng)[0], reused[1], _row(rng)[0]]),
                          ("Run 3", [base_a[0], _row(rng)[0], reused[2]])]
            elif kind == "clean":
                rows_b = [("Baseline", _row(rng)), ("Proposed", _row(rng))]
            elif kind == "reordered":   # columns swapped: no exact row match
                rows_b = [("Baseline", _row(rng)), (label_b, [reused[2], reused[0], reused[1]])]
            else:
                rows_b = [("Baseline", _row(rng)), (label_b, reused)]
            _write_pdf(d / "a.pdf", layout(title_a, doi_a, mat_a, rows_a, refs_a))
            if kind in ("si_family", "version_family"):
                if kind == "si_family":   # the paper's own SI repeats its table
                    b_title, b_doi = f"Supporting Information for: {title_a}", doi_a
                else:                     # the preprint of the same paper
                    b_title, b_doi = title_a, f"10.48550/arXiv.{gid}"
                _write_pdf(d / "b.pdf", layout(b_title, b_doi, mat_a, rows_a, FILLER_REFS))
                groups.append({"id": gid, "kind": kind, "dir": str(d),
                               "expected": EXPECTED[kind]})
                continue
            _write_pdf(d / "b.pdf", layout(f"Synthetic coding study {gid} part two", doi_b,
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
            if k not in self.total:
                continue
            n = self.total.get(k, 0)
            lines.append(f"{k:<14} {self.found.get(k, 0):>3} / {n:<6}"
                         f"{self.right_class.get(k, 0):>5} / {n:<9}{EXPECTED[k]}")
        return "\n".join(lines)


def run(out_dir: Path, n_per_type: int = 4, seed: int = 0,
        types: tuple[str, ...] = TYPES, hard: bool = False) -> SetBenchResult:
    from ..fingerprint.corpus import run_set

    out_dir.mkdir(parents=True, exist_ok=True)
    res = SetBenchResult()
    for g in generate(out_dir / "papers", n_per_type, seed, types, hard):
        d = Path(g["dir"])
        run_set([d / "a.pdf", d / "b.pdf"], d / "set")
        findings = json.loads((d / "set" / "findings.json").read_text("utf-8"))
        want = ("fingerprint.curves.v1" if g["kind"] in CURVE_TYPES
                else "fingerprint.rare_numbers.v1" if g["kind"] == "numbers"
                else "fingerprint.table_rows_partial.v1" if g["kind"] == "reordered"
                else "fingerprint.table_rows.v1")
        rows = [f for f in findings if f["detector"] == want]
        classes = [f["extra"].get("reuse_class") for f in rows]
        kind = g["kind"]
        res.total[kind] = res.total.get(kind, 0) + 1
        if kind in ("si_family", "version_family"):
            corpus = (d / "set" / "CORPUS.md").read_text("utf-8")
            ok_found = "Treated as one work" in corpus
            ok_class = ok_found and not rows
        elif kind in ("clean", "curve_clean"):
            ok_found = not findings
            ok_class = not findings
        elif kind == "numbers":
            # shared numbers alone cannot say what was reused: the class stays undetermined
            ok_found = bool(rows)
            ok_class = bool(rows) and all(c is None for c in classes) and not any(
                f["detector"] == "fingerprint.table_rows.v1" for f in findings)
        else:
            ok_found = bool(rows)
            ok_class = g["expected"] in classes
        res.found[kind] = res.found.get(kind, 0) + int(ok_found)
        res.right_class[kind] = res.right_class.get(kind, 0) + int(ok_class)
        res.details.append({"group": g["id"], "kind": kind, "expected": g["expected"],
                            "classes": classes, "n_findings": len(findings)})
    (out_dir / "set_bench.json").write_text(json.dumps(res.details, indent=1), "utf-8")
    return res
