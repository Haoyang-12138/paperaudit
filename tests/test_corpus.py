"""Cross-paper fingerprints and recurrence on three synthetic papers."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from fixtures_pdf import make_pdf, prose_lines

from paperaudit.fingerprint.corpus import run_set

CAPTION = "Table 1. Rate savings of the synthetic coders (BD-rate)."


def paper(title: str, doi: str, rows: list[tuple[str, str, str, str]],
          refs: list[str], caption: str = CAPTION) -> list:
    ops = [("text", 56, 60, title), ("text", 56, 74, f"doi:{doi}"), *prose_lines(90, 3),
           ("text", 56, 140, caption),
           ("line", 56, 148, 420, 148),
           ("text", 56, 162, "Method"), ("text", 200, 162, "Set A BD-rate (%)"),
           ("text", 300, 162, "Set B BD-rate (%)"), ("text", 400, 162, "Set C BD-rate (%)"),
           ("line", 56, 168, 480, 168)]
    for i, (k, a, b, c) in enumerate(rows):
        y = 182 + 14 * i
        ops += [("text", 56, y, k), ("text", 200, y, a), ("text", 300, y, b), ("text", 400, y, c)]
    y = 182 + 14 * len(rows)
    ops += [("line", 56, y, 480, y), *prose_lines(y + 30, 4), ("text", 56, y + 120, "References")]
    for i, r in enumerate(refs, 1):
        ops.append(("text", 56, y + 134 + 14 * i, f"[{i}] {r}"))
    return ops


ROW = ("Ours", "-31.427", "-44.183", "-104.552")
FILLER = ["Z. Synth, Filler synthetic work one, J. Synth. 2018.",
          "Y. Synth, Filler synthetic work two, J. Synth. 2019.",
          "X. Synth, Filler synthetic work three, J. Synth. 2017."]


def test_set_matches_and_recurrence(tmp_path):
    a = make_pdf(tmp_path / "a.pdf", [paper(
        "Synthetic coding of layered light signals", "10.5555/set.a",
        [("Base", "-10.112", "-12.407", "-15.993"), ROW], FILLER)])
    # B: A's numbers under another label, A not cited → P-candidate
    b = make_pdf(tmp_path / "b.pdf", [paper(
        "Another synthetic study of coding methods", "10.5555/set.b",
        [("Base", "-9.875", "-11.002", "-14.106"), ("Proposed", *ROW[1:])], FILLER)])
    # C: same row, same label, cites A → legitimate reuse
    c = make_pdf(tmp_path / "c.pdf", [paper(
        "Follow-up synthetic comparison of coders", "10.5555/set.c",
        [("Ours", *ROW[1:]), ("Other", "-20.871", "-22.630", "-25.019")],
        [*FILLER, ("A. Synth, Synthetic coding of layered light signals, J. Synth. 2024. "
         "doi:10.5555/set.a")])])
    summary = run_set([a, b, c], tmp_path / "set")
    findings = json.loads((tmp_path / "set" / "findings.json").read_text("utf-8"))
    rows = {tuple(f["extra"]["papers"]): f for f in findings
            if f["detector"] == "fingerprint.table_rows.v1"}
    assert rows[("a", "b")]["extra"]["reuse_class"] == "P-candidate"
    assert "R" in rows[("a", "b")]["intent_tags"]
    assert rows[("a", "c")]["extra"]["reuse_class"] == "legit_reuse"
    assert rows[("a", "c")]["intent_tags"] == []
    # every paper reports a BD-rate below −100 %: the same anomaly recurs
    assert any(d.startswith("range.metric_domain") for d in summary["recurring"])
    corpus = (tmp_path / "set" / "CORPUS.md").read_text("utf-8")
    assert "Recurrence" in corpus
    # matches grouped by reuse class, the serious ones first
    assert corpus.index("### P-candidate") < corpus.index("### legit_reuse")
    assert "| match | disclosed | same identity | role | main result | evidence |" in corpus


def test_cited_reuse_under_another_identity_is_not_legit(tmp_path):
    cap_a = "Table 1. Rate savings measured on alloy 5083 plates (BD-rate)."
    cap_d = "Table 1. Rate savings measured on alloy 6061 plates (BD-rate)."
    a = make_pdf(tmp_path / "a.pdf", [paper(
        "Synthetic coding of layered light signals", "10.5555/set.a",
        [("Base", "-10.112", "-12.407", "-15.993"), ROW], FILLER, cap_a)])
    d = make_pdf(tmp_path / "d.pdf", [paper(
        "A later synthetic study on another material", "10.5555/set.d",
        [ROW, ("Other", "-20.871", "-22.630", "-25.019")],
        [*FILLER, ("A. Synth, Synthetic coding of layered light signals, J. Synth. 2024. "
         "doi:10.5555/set.a")], cap_d)])
    run_set([a, d], tmp_path / "set")
    findings = json.loads((tmp_path / "set" / "findings.json").read_text("utf-8"))
    row = next(f for f in findings if f["detector"] == "fingerprint.table_rows.v1")
    assert row["extra"]["reuse_class"] == "P-candidate"
    assert row["extra"]["identity"]["material"]["consistent"] is False
