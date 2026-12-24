"""ACQ-07: in strict mode a report citing a DOI outside the paper and fetched metadata fails."""
from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.pipeline import UnverifiedDOIError, run_pdf, save_findings

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-37.000"])]


def _run(tmp_path: Path) -> object:
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, _paper("Synthetic DOI study", "10.5555/doi-own", "alloy 5083", ROWS,
                           FILLER_REFS))
    return run_pdf(pdf, tmp_path / "a", evidence=False)


def _inject_unknown(res: object) -> None:
    f = res.findings[0] if res.findings else None   # type: ignore[attr-defined]
    assert f is not None
    f.missing.append("compare with 10.5555/not-in-cache-xyz")


def test_unknown_doi_fails_in_strict_mode(tmp_path: Path,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    res = _run(tmp_path)
    _inject_unknown(res)
    monkeypatch.setenv("PAPERAUDIT_STRICT_DOI", "1")
    with pytest.raises(UnverifiedDOIError, match="not-in-cache-xyz"):
        save_findings(res)  # type: ignore[arg-type]
    assert not (tmp_path / "a" / "report" / "REPORT.md").exists()
    assert (tmp_path / "a" / "report" / "REPORT.unverified_dois.md").exists()


def test_unknown_doi_is_listed_by_default(tmp_path: Path,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PAPERAUDIT_STRICT_DOI", raising=False)
    res = _run(tmp_path)
    _inject_unknown(res)
    save_findings(res)  # type: ignore[arg-type]
    assert "not-in-cache-xyz" in (tmp_path / "a" / "report" / "REPORT.md").read_text("utf-8")


def test_known_doi_passes_strict_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PAPERAUDIT_STRICT_DOI", "1")
    _run(tmp_path)        # the paper's own DOI is in its text
    assert (tmp_path / "a" / "report" / "REPORT.md").exists()
