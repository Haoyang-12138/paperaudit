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


def test_data_nature_from_table_text() -> None:
    from paperaudit.extract.table_values import data_nature
    from paperaudit.models import DataNature as N

    assert data_nature("Method A [12]", "PSNR", "Table 1. Results.") == N.cited
    assert data_nature("Ours", "Simulated loss (dB)", "Table 2.") == N.simulated
    assert data_nature("Sample 1", "Fitted T2 (µs)", "Table 3.") == N.fitted
    assert data_nature("Average", "PSNR", "Table 1.") == N.derived
    assert data_nature("S1", "R (Ω)", "Table 4. Measured resistance of the samples.") == N.measured
    assert data_nature("S1", "R (Ω)", "Table 5. Simulated and measured resistance.") == N.unknown
    assert data_nature("S1", "R (Ω)", "Table 6. Resistance of the samples.") == N.unknown


def test_curve_nature_from_caption() -> None:
    from paperaudit.extract.table_values import curve_nature
    from paperaudit.models import DataNature as N

    both = {"line", "markers"}
    cap = "Fig. 4. Measured transmission (symbols) and simulated spectra (lines)."
    assert curve_nature(cap, "markers", both) is N.measured
    assert curve_nature(cap, "line", both) is N.simulated
    assert curve_nature(cap, "line", {"line"}) is N.unknown     # no markers: cannot tell which
    assert curve_nature("Fig. 2. Linear fit of the decay.", "line", {"line"}) is N.fitted
    assert curve_nature("Fig. 3. Measured spectra.", "line", {"line"}) is N.measured
    assert curve_nature("Fig. 5. Spectra.", "line", {"line"}) is N.unknown


def test_curves_written_with_nature_and_old_ledger_migrated(tmp_path: Path) -> None:
    import sqlite3
    from types import SimpleNamespace as NS

    from paperaudit.ledger import insert_curves

    old = sqlite3.connect(tmp_path / "old.sqlite")          # a version-1 ledger
    old.execute("CREATE TABLE curves (id TEXT PRIMARY KEY, doc_id TEXT, status TEXT)")
    old.execute("PRAGMA user_version = 1")
    old.commit()
    old.close()
    conn = open_ledger(tmp_path / "old.sqlite")
    assert "data_nature" in {r[1] for r in conn.execute("PRAGMA table_info(curves)")}
    conn.close()
    conn = open_ledger(tmp_path / "l.sqlite")
    insert_document(conn, "D1", "0" * 64, "x.pdf", "x", "2026-01-01T00:00:00Z")
    c = NS(id="c1", figure="Fig. 4", panel=1, kind="markers", x_scale="linear",
           y_scale="linear", points=[(0, 1)], pts_pdf=[], style={}, x_res=0.1, y_res=0.1,
           status="ok")
    line = NS(**{**vars(c), "id": "c2", "kind": "line"})
    insert_curves(conn, "D1", [c, line],
                  {"Fig. 4": "Fig. 4. Measured data (symbols) and simulated spectra (lines)."})
    got = dict(conn.execute("SELECT id, data_nature FROM curves").fetchall())
    assert got == {"D1:c1": "measured", "D1:c2": "simulated"}
