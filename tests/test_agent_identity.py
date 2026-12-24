"""UND-03 / FP-05: agent-proposed identities, verified by code, decide undetermined matches."""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("matplotlib")

from paperaudit.agent.tools import Toolbox
from paperaudit.eval.set_inject import FILL, FILLER_REFS, _walk
from paperaudit.fingerprint.corpus import run_set


def _paper(path: Path, title: str, sample: str, ys: list[float]) -> None:
    import matplotlib

    matplotlib.use("pdf")
    matplotlib.rcParams["pdf.fonttype"] = 42
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(8.27, 11.69))
    ax = fig.add_axes((0.15, 0.50, 0.7, 0.25))
    ax.plot([float(i) for i in range(len(ys))], ys, "-", lw=1)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Signal (mV)")
    lines = [(0.95, title, 11), (0.93, f"doi:10.5555/ident.{sample}", 8), (0.90, "Abstract. We report a signal measurement.", 8),
             (0.88, FILL, 8), (0.44, "Fig. 1. Recorded signal.", 8),
             (0.40, f"The trace in Fig. 1 was recorded on specimen {sample}.", 8),
             (0.35, "5. Conclusions", 9), (0.33, "The signal is stable.", 8),
             (0.30, "References", 9)]
    lines += [(0.28 - 0.02 * i, f"[{i + 1}] {r}", 8) for i, r in enumerate(FILLER_REFS)]
    for y, t, size in lines:
        fig.text(0.08, y, t, fontsize=size)
    fig.savefig(path)
    plt.close(fig)


@pytest.fixture(scope="module")
def pdfs(tmp_path_factory: pytest.TempPathFactory) -> list[Path]:
    d = tmp_path_factory.mktemp("ident")
    ys = _walk(random.Random(5))
    _paper(d / "a.pdf", "Synthetic signal study one", "S-17", ys)
    _paper(d / "b.pdf", "Synthetic signal study two", "S-42", ys)
    return [d / "a.pdf", d / "b.pdf"]


def test_agent_identity_decides_undetermined_match(pdfs: list[Path], tmp_path: Path) -> None:
    out = tmp_path / "set"
    s = run_set(pdfs, out, seed=pdfs[0])
    cross = json.loads((out / "findings.json").read_text())
    assert cross and all(f["extra"]["reuse_class"] is None for f in cross)   # undetermined
    todo = (out / "agent" / "AGENT_TODO.md").read_text()
    assert "## Undetermined cross-paper matches" in todo and "a Fig. 1 ↔ b Fig. 1" in todo
    tb = Toolbox.open(out / "agent")
    bad = [tb.call("record_identity", paper="a", item="Fig. 1", kind="sample", value="S-99",
                   quote="The trace in Fig. 1 was recorded on specimen S-17."),
           tb.call("record_identity", paper="a", item="Fig. 1", kind="sample", value="S-17",
                   quote="The trace in Fig. 1 was recorded on specimen S-18."),
           tb.call("record_identity", paper="a", item="Fig. 2", kind="sample", value="S-17",
                   quote="The trace in Fig. 1 was recorded on specimen S-17."),
           tb.call("record_identity", paper="a", item="Fig. 1", kind="mood", value="S-17",
                   quote="The trace in Fig. 1 was recorded on specimen S-17.")]
    assert [b["recorded"] for b in bad] == [False] * 4             # value / quote / item / kind
    for p, v in (("a", "S-17"), ("b", "S-42")):
        r = tb.call("record_identity", paper=p, item="Figure 1", kind="sample", value=v,
                    quote=f"The trace in Fig. 1 was recorded on specimen {v}.")
        assert r["recorded"], r
    s = run_set(pdfs, out, seed=pdfs[0])
    st = {d["paper"]: d for d in s["plan"]}
    assert "cross_paper" in st["b"]["reasons"]                    # now P-candidate → escalates
    md = Path(s["report"]).read_text()
    assert "undetermined → P-candidate" in md and "sample: S-17 vs S-42" in md
    # the stored set-level findings are untouched: the reclassification is a separate record
    assert all(f["extra"]["reuse_class"] is None
               for f in json.loads((out / "findings.json").read_text()))


def test_same_agent_identity_gives_reporting_issue(pdfs: list[Path], tmp_path: Path) -> None:
    from paperaudit.agent.identity import reclassify

    out = tmp_path / "set"
    run_set(pdfs, out, seed=pdfs[0])
    cross = json.loads((out / "findings.json").read_text())
    tb = Toolbox.open(out / "agent")
    names = {h.doc_id: n for n, h in tb.papers.items()}
    recs = [{"paper": p, "item": "Fig. 1", "kind": "sample", "value": "S-17"} for p in "ab"]
    got = reclassify(cross, recs, names)
    assert {f["extra"]["reuse_class"] for f in got} == {"reporting_issue"}
    assert reclassify(cross, [], names) == cross                    # nothing to decide with
