"""SYN-03: REPORT.zh.md translates the report frame and keeps the evidence as written."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.pipeline import run_pdf
from paperaudit.synth.zh import translate

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-39.000"])]


def test_chinese_report_is_written_and_keeps_observations(tmp_path: Path) -> None:
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, _paper("Synthetic zh study", "10.5555/zh", "alloy 5083", ROWS, FILLER_REFS))
    res = run_pdf(pdf, tmp_path / "a", evidence=False)
    en = res.report.read_text("utf-8")
    zh = (res.report.parent / "REPORT.zh.md").read_text("utf-8")
    assert "## 概要" in zh and "## 待查发现" in zh and "## Summary" not in zh
    for f in res.open_findings:                     # evidence text is unchanged
        assert f.observed in zh and f.observed in en


def test_status_words_only_translated_in_coverage_rows() -> None:
    md = "| `x.v1` | candidate | 1 | 1 |  |\nThe word candidate stays here."
    out = translate(md)
    assert "| 候选 |" in out and "The word candidate stays here." in out
