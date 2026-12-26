"""Docling second path (EXT-04): disagreeing cells marked uncertain; not run without docling."""
from __future__ import annotations

from pathlib import Path

from test_table_detectors import mk

from paperaudit.understand.vision import docling_check


def test_disagreement_marks_cells_uncertain() -> None:
    t = mk(["Method", "PSNR", "SSIM"], [["A", "31.42", "0.912"], ["B", "30.10", "0.900"]])
    grids = [[["Method", "PSNR", "SSIM"], ["A", "31.42", "0.912"], ["B", "30.70", "0.900"]]]
    notes = docling_check(Path("x.pdf"), [t], grids)
    b = t.rows[1].cells
    assert b[1].status == "extraction_uncertain" and b[2].status == "ok"
    assert all(c.status == "ok" for c in t.rows[0].cells[1:])
    assert "4 cells, 1 disagree" in notes[0]


def test_ambiguous_or_missing_rows_are_not_compared() -> None:
    t = mk(["Method", "PSNR"], [["A", "31.42"], ["B", "30.10"]])
    grids = [[["A", "99.99"], ["A", "31.42"]]]         # two Docling rows named A: ambiguous
    assert docling_check(Path("x.pdf"), [t], grids) == ["docling second path: no table row matched"]
    assert all(c.status == "ok" for r in t.rows for c in r.cells[1:])


def test_not_installed_is_not_run(monkeypatch) -> None:
    import paperaudit.understand.vision as v

    monkeypatch.setattr(v, "docling_tables", lambda pdf: None)
    assert docling_check(Path("x.pdf"), []) == ["docling second path: not run (docling not installed)"]
