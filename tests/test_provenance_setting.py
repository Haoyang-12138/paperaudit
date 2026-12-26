"""Setting alignment of copied baselines (PRV-02): re-run claims and protocol mismatches."""

from __future__ import annotations

from decimal import Decimal

from paperaudit.extract.tables import Cell, Table, TableRow
from paperaudit.provenance.match import provenance_findings, rerun_claim, setting_mismatch
from paperaudit.provenance.references import BaselineCitation


def table(tid: str, caption: str, rows: list[tuple[str, str, str]]) -> Table:
    out = []
    for i, (key, a, b) in enumerate(rows):
        cells = [Cell(i, 0, key, None, status="text")] + [
            Cell(i, j, v, None, value=Decimal(v), decimals=len(v.split(".")[1]))
            for j, v in ((1, a), (2, b))]
        out.append(TableRow(i, key, cells, 1))
    return Table(id=tid, pages=[1], caption=caption, columns=["Method", "PSNR", "SSIM"],
                 header_rows=[], rows=out)


OURS = table("T1", "Table 1. Results on the Alpha dataset.",
             [("MethodA [3]", "31.42", "0.912"), ("Ours", "33.07", "0.934")])
CITE = [BaselineCitation("T1", "MethodA [3]", ["3"], "row")]


def run(source_caption: str, text: str = "") -> dict:
    src = table("S1", source_caption, [("MethodA", "31.42", "0.912")])
    (f,) = provenance_findings("D", [OURS], CITE, {"3": [src]}, text)
    return {"outcome": f.extra["outcome"], "severity": f.severity.value, "extra": f.extra}


def test_copied_same_setting_is_plain_copy():
    assert run("Table 2. Results on the Alpha dataset.")["outcome"] == "copied"
    assert run("Table 2. Results.")["outcome"] == "copied"        # nothing stated: no claim


def test_copied_under_another_setting():
    got = run("Table 2. Results on the Beta dataset.")
    assert got["outcome"] == "protocol_mismatch" and got["severity"] == "minor"
    assert got["extra"]["settings"] == {"dataset": (["alpha"], ["beta"])}


def test_copied_although_text_says_rerun():
    text = "For a fair comparison we re-trained all baselines with the authors' code."
    got = run("Table 2. Results on the Alpha dataset.", text)
    assert got["outcome"] == "copied_claimed_rerun" and got["severity"] == "major"
    assert "re-trained" in got["extra"]["rerun_sentence"]


def test_rerun_claim_and_mismatch_helpers():
    assert rerun_claim("Baseline numbers are taken from the original papers.") is None
    assert rerun_claim("We reproduced the competing methods on our hardware.")
    assert setting_mismatch("measured at 300 K", "measured at 27 °C") == {}   # same temperature
    assert setting_mismatch("at 300 K", "at 77 K") == {"temperature": (["300 K"], ["77 K"])}


def test_rows_attributed_in_the_text() -> None:
    from paperaudit.provenance.references import text_baseline_citations

    t = table("T1", "Table 1. Results.", [("MethodA", "31.42", "0.912"),
                                          ("MethodB", "30.10", "0.900"),
                                          ("Ours", "33.07", "0.934")])
    text = ("Results of MethodA are taken from [3]. MethodB was trained by us. "
            "The numbers of MethodB-large are reported in [5].")
    got = text_baseline_citations(text, [t])
    assert [(c.row, c.refs, c.where) for c in got] == [("MethodA", ["3"], "text")]
    # already marked in the table: left to the table
    have = [BaselineCitation("T1", "MethodA", ["3"], "row")]
    assert text_baseline_citations(text, [t], have=have) == []
    # a match found this way is checked like a table-marked baseline
    src = table("S1", "Table 2. Results.", [("MethodA", "31.42", "0.912")])
    (f,) = provenance_findings("D", [t], got, {"3": [src]})
    assert f.extra["outcome"] == "copied"
