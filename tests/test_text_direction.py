"""consistency.text_direction.v1: known-positive and known-negative fixtures."""
from __future__ import annotations

from decimal import Decimal

from paperaudit.detectors.text_direction import apply
from paperaudit.extract.tables import Cell, Table, TableRow


def _table(rows: list[tuple[str, list[str]]], cols: list[str] | None = None,
           tid: str = "Table 1") -> Table:
    cols = cols or ["Method", "Error (mm)", "Time (s)"]
    out = []
    for i, (key, vals) in enumerate(rows):
        cells = [Cell(row=i, col=0, raw=key, bbox=None, status="text")]
        for j, v in enumerate(vals, 1):
            dec = len(v.split(".")[1]) if "." in v else 0
            cells.append(Cell(row=i, col=j, raw=v, bbox=None,
                              value=Decimal(v.replace("−", "-")), decimals=dec))
        out.append(TableRow(index=i, key=key, cells=cells, page=1))
    return Table(id=tid, pages=[1], caption="", columns=cols, header_rows=[cols], rows=out)


T = _table([("Baseline", ["0.42", "12.1"]), ("Proposed", ["0.31", "15.4"])])


def test_contradicted_direction_is_flagged() -> None:
    text = "As Table 1 shows, Proposed has a higher error than Baseline in all runs."
    f, n = apply("D", text, [T])
    assert n == 1 and len(f) == 1
    assert f[0].extra["rows"] == ["Proposed", "Baseline"] and f[0].severity.value == "minor"


def test_true_direction_is_not_flagged() -> None:
    f, n = apply("D", "In Table 1, Proposed has a lower error than Baseline overall.", [T])
    assert n == 1 and f == []
    f, n = apply("D", "In Table 1, Proposed needs more time than Baseline per frame.", [T])
    assert n == 1 and f == []


def test_ambiguous_statements_are_not_tested() -> None:
    # no column named and two numeric columns
    assert apply("D", "In Table 1, Proposed scores higher than Baseline on the whole.",
                 [T]) == ([], 0)
    # a row that is not in the table
    assert apply("D", "In Table 1, Proposed has a higher error than Other here.", [T]) == ([], 0)
    # a different table is cited and the paper has two
    t2 = _table([("A", ["1.0"]), ("B", ["2.0"])], ["Method", "Error (mm)"], "Table 2")
    assert apply("D", "In Table 2, Proposed has a higher error than Baseline here.",
                 [T, t2]) == ([], 0)


def test_within_precision_is_not_flagged() -> None:
    t = _table([("Baseline", ["0.4"]), ("Proposed", ["0.4"])], ["Method", "Error (mm)"])
    f, n = apply("D", "In Table 1, Proposed has a higher error than Baseline overall.", [t])
    assert n == 1 and f == []


def test_sign_ambiguity_is_not_flagged() -> None:
    # savings printed as negative rates: "larger savings" can mean a more negative value
    t = _table([("Baseline", ["−10.1"]), ("Proposed", ["−31.4"])], ["Method", "Savings (%)"])
    f, n = apply("D", "In Table 1, Proposed gives larger savings than Baseline overall.", [t])
    assert n == 1 and f == []


def test_uncertain_cell_is_not_tested() -> None:
    t = _table([("Baseline", ["0.42"]), ("Proposed", ["0.31"])], ["Method", "Error (mm)"])
    t.rows[1].cells[1].status = "extraction_uncertain"
    assert apply("D", "In Table 1, Proposed has a higher error than Baseline overall.",
                 [t]) == ([], 0)


ONE = _table([("Baseline", ["0.42"]), ("Proposed", ["0.31"])], ["Method", "Error (mm)"])


def test_reviewer_negatives_are_not_tested() -> None:
    for text in ("In Table 1, Proposed does not have a higher error than Baseline overall.",
                 "In Table 2, Proposed has a higher error than Baseline overall.",
                 "In Fig. 2, Proposed has a higher error than Baseline overall.",
                 "In Table 1, Proposed has a higher speed than Baseline overall.",
                 "If Proposed had a higher error than Baseline in Table 1, it would fail."):
        assert apply("D", text, [ONE]) == ([], 0), text


def test_single_table_controls() -> None:
    f, n = apply("D", "In Table 1, Proposed has a higher error than Baseline overall.", [ONE])
    assert n == 1 and len(f) == 1
    f, n = apply("D", "Proposed has a higher error than Baseline in our runs overall.", [ONE])
    assert n == 1 and len(f) == 1        # no source cited, one table: checked
    f, n = apply("D", "In Table 1, Proposed has a lower error than Baseline overall.", [ONE])
    assert n == 1 and f == []


SENT = "In Table 1, Proposed has a higher error than Baseline overall."


def _two(base: str, prop: str) -> Table:
    t = _table([("Baseline", ["1"]), ("Proposed", ["1"])], ["Method", "Error (mm)"])
    from paperaudit.extract.numparse import parse_number
    for row, raw in zip(t.rows, (base, prop), strict=True):
        pn = parse_number(raw)
        c = row.cells[1]
        c.raw, c.value, c.decimals = raw, pn.value, pn.decimals
    return t


def test_bound_cell_is_not_compared() -> None:
    assert apply("D", SENT, [_two("0.42", ">0.31")]) == ([], 0)
    assert apply("D", SENT, [_two("0.42", "0.31 ± 0.20")]) == ([], 0)


def test_scientific_cells_use_scaled_precision() -> None:
    f, n = apply("D", SENT, [_two("2.0e-3", "1.0e-3")])
    assert n == 1 and len(f) == 1
    f, n = apply("D", SENT, [_two("2.0", "1.0")])            # unscaled control
    assert n == 1 and len(f) == 1
    f, n = apply("D", SENT, [_two("1.0e-3", "2.0e-3")])      # true statement
    assert n == 1 and f == []
    f, n = apply("D", SENT, [_two("1.01e-3", "1.0e-3")])     # overlapping display intervals
    assert n == 1 and f == []
