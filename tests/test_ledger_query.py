"""LED-01: typed ledger reads (Decimal, never float)."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.ledger import open_ledger, query_values
from paperaudit.pipeline import run_pdf

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-34.450"])]


def test_query_values_filters_and_reads_decimals(tmp_path: Path) -> None:
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, _paper("Synthetic ledger study", "10.5555/led", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "a", evidence=False)
    conn = open_ledger(tmp_path / "a" / "ledger.sqlite")
    allv = query_values(conn, table_id="Table 1")
    assert len(allv) == 9 and all(isinstance(v.value, Decimal) for v in allv)
    row = query_values(conn, table_id="Table 1", row_key="Proposed")
    assert [v.raw for v in row] == ["-31.427", "-44.183", "-52.906"]
    assert row[0].value == Decimal("-31.427") and row[0].half_unit == Decimal("0.0005")
    assert query_values(conn, table_id="Table 9") == []
