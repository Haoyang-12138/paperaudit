"""Ledger batch writes: values read back with their exact Decimal, raw text and precision."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from test_table_detectors import mk

from paperaudit.extract.table_values import table_values
from paperaudit.ledger import (
    insert_document,
    insert_values,
    open_ledger,
    query_values,
    split_locator,
)


def test_values_round_trip(tmp_path: Path) -> None:
    t = mk(["Method", "PSNR (dB)", "Error"], [["Ours", "33.142", "1.20E-13"],
                                             ["Base", "31.000", "0.0007"]])
    vals = table_values("D1", t)
    conn = open_ledger(tmp_path / "l.sqlite")
    insert_document(conn, "D1", "0" * 64, "x.pdf", "x", "2026-01-01T00:00:00Z")
    assert insert_values(conn, "D1", vals) == len(vals)
    conn.commit()
    back = {(v.row_key, v.col_key): v for v in query_values(conn, "Table 1")}
    assert back[("Ours", "PSNR (dB)")].value == Decimal("33.142")
    assert back[("Base", "PSNR (dB)")].raw == "31.000"
    assert back[("Ours", "Error")].value == Decimal("1.20E-13")
    assert back[("Base", "Error")].value == Decimal("0.0007")
    conn.close()


def test_split_locator() -> None:
    assert split_locator("Table 3, row 'Ours', col 'PSNR'") == ("Table 3", "Ours", "PSNR")
    assert split_locator("Fig. 2") == (None, None, None)
