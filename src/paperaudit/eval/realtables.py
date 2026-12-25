"""Errors planted in tables extracted from real papers (task EVA-01).

The synthetic injection bench (``bench inject``) draws its own PDFs, so its tables have one
tidy layout. This bench takes the user's real PDFs, extracts their tables with the normal
pipeline, and plants errors in copies of those tables (not in the PDF):

* ``dup_row``  — the numbers of one data row overwrite another row's numbers;
* ``avg_row``  — a correct "Average" row is appended, then one of its cells is moved by
  10 % (and at least 5 units of the printed precision);
* clean variants — the table as extracted, and with a correct "Average" row appended.

A plant the detector could not test is counted as "not testable", not as a miss: an Average
row over members that are not cleanly extracted (the detector reports not_run), or a
duplicated row with too few significant digits to be told from a coincidence (the row
detector ignores those by design). The shift of the Average cell exceeds the members'
rounding.

Every table detector runs on every variant. Reported per type: how many variants the expected
detector caught, and how many clean variants got any open finding from any table detector
(baseline-citation notes excluded, as in ``bench inject``). Nothing from the PDFs is written
to the repository; the report names papers only by the file stem the user passed in.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

EXPECTED = {"dup_row": "dup.table_rows", "avg_row": "recompute.derived"}
IGNORED = ("provenance.baseline_tagging",)
MIN_ROWS = 3
MIN_NUM = 3


@dataclass
class Result:
    injected: dict[str, int] = field(default_factory=dict)
    caught: dict[str, int] = field(default_factory=dict)
    clean: int = 0
    clean_flagged: int = 0
    flagged_by: dict[str, int] = field(default_factory=dict)
    tables_used: int = 0
    papers: int = 0
    misses: list[str] = field(default_factory=list)
    untestable: dict[str, int] = field(default_factory=dict)


def _numeric(cell: Any) -> bool:
    return cell.status == "ok" and cell.value is not None


def _data_rows(t: Any) -> list[Any]:
    from ..extract.table_values import SUMMARY_KEY

    return [r for r in t.rows if not SUMMARY_KEY.search(r.key or "")
            and sum(_numeric(c) for c in r.cells[1:]) >= MIN_NUM]


def _cols(t: Any, rows: list[Any]) -> list[int]:
    """Columns numeric in every given row."""
    n = min(len(r.cells) for r in rows)
    return [j for j in range(1, n) if all(_numeric(r.cells[j]) for r in rows)]


def _set(cell: Any, value: Decimal, decimals: int) -> None:
    q = Decimal(1).scaleb(-decimals)
    v = value.quantize(q, rounding=ROUND_HALF_UP)
    cell.value, cell.decimals, cell.raw = v, decimals, f"{v:f}"


def _with_average(t: Any, rows: list[Any], cols: list[int]) -> tuple[Any, Any]:
    from ..extract.tables import Cell, TableRow

    out = copy.deepcopy(t)
    from ..extract.table_values import SUMMARY_KEY

    # average over every non-summary row with a number in the column, as a reader (and
    # recompute.derived) would, not only over the rows used to choose the columns
    body = [r for r in out.rows if not SUMMARY_KEY.search(r.key or "")]
    last = out.rows[-1]
    cells = [Cell(row=len(out.rows), col=0, raw="Average", bbox=None, status="text")]
    for j in range(1, len(last.cells)):
        c = Cell(row=len(out.rows), col=j, raw="", bbox=None, status="empty")
        src = [r for r in body if j < len(r.cells) and _numeric(r.cells[j])]
        if j in cols and src:
            vals = [r.cells[j].value for r in src]
            dec = max(r.cells[j].decimals or 0 for r in src)
            _set(c, sum(vals, Decimal(0)) / len(vals), dec)
            c.status = "ok"
        cells.append(c)
    row = TableRow(index=len(out.rows), key="Average", cells=cells, page=last.page)
    out.rows.append(row)
    return out, row


def variants(t: Any, rng: random.Random) -> list[tuple[str, Any, str]]:
    """(kind, table, note) for one extracted table; empty if it has too few numeric rows."""
    rows = _data_rows(t)
    if len(rows) < MIN_ROWS:
        return []
    cols = _cols(t, rows)
    if len(cols) < MIN_NUM:
        return []
    out: list[tuple[str, Any, str]] = [("clean", copy.deepcopy(t), "as extracted")]
    avg, _ = _with_average(t, rows, cols)
    out.append(("clean", avg, "with a correct Average row"))
    bad = copy.deepcopy(avg)
    j = rng.choice(cols)
    cell = bad.rows[-1].cells[j]
    dec = cell.decimals or 0
    # beyond rounding: the mean of members printed to d decimals is itself only known to
    # ±half a unit of d, so the shift is at least 5 units of the members' precision
    member_dec = min(r.cells[j].decimals or 0 for r in rows)
    step = max(abs(cell.value) * Decimal("0.10"), Decimal(5).scaleb(-member_dec))
    _set(cell, cell.value + step * rng.choice([-1, 1]), dec)
    out.append(("avg_row", bad, f"Average, column {j} moved by {step}"))
    from ..detectors.t0.dup_rows import informative

    pairs = [(a, b) for a in range(len(rows)) for b in range(len(rows)) if a != b]
    rng.shuffle(pairs)
    for a, b in pairs:
        raws = [rows[a].cells[jj].raw for jj in cols]
        if not informative(raws):
            continue
        dup = copy.deepcopy(t)
        ka, kb = rows[a].key, rows[b].key
        ra = next(r for r in dup.rows if r.key == ka)
        rb = next(r for r in dup.rows if r.key == kb)
        for jj in cols:
            rb.cells[jj] = copy.deepcopy(ra.cells[jj])
        out.append(("dup_row", dup, f"row {kb!r} overwritten with the numbers of {ka!r}"))
        break
    else:       # no row carries enough digits to be told from a coincidence
        out.append(("dup_row", None, "no informative row"))
    return out


def _run_all(doc_id: str, table: Any) -> list[Any]:
    from ..detectors import all_detectors, execute
    from ..detectors.base import DetectorContext
    from ..extract.table_values import table_values

    values = table_values(doc_id, table)
    available = {"tables", "values"} | ({"metric_labels"} if any(v.metric for v in values)
                                        else set())
    ctx = DetectorContext(doc_id=doc_id, tables=[table], values=values, available=available)
    found = []
    for cls in all_detectors().values():
        if "tables" not in getattr(cls, "requires", set()) and \
                "values" not in getattr(cls, "requires", set()):
            continue
        det = cls()
        if not det.requires <= available:
            continue
        found += [f for f in execute(det, ctx).findings if f.status.value == "candidate"]
    return found


def _tested(doc_id: str, table: Any, prefix: str) -> bool:
    """Whether the detector ``prefix`` tested anything on ``table`` (else a planted error
    there says nothing about it)."""
    from ..detectors import all_detectors, execute
    from ..detectors.base import DetectorContext
    from ..extract.table_values import table_values

    values = table_values(doc_id, table)
    ctx = DetectorContext(doc_id=doc_id, tables=[table], values=values,
                          available={"tables", "values"})
    return any(execute(cls(), ctx).n_tested > 0 for k, cls in all_detectors().items()
               if k.startswith(prefix))


def run(pdfs: list[Path], seed: int = 0) -> Result:
    from ..extract.captions import locate
    from ..extract.layout import analyze_document
    from ..extract.pdf import PdfDocument
    from ..extract.tables import extract_tables

    rng = random.Random(seed)
    res = Result()
    for pdf in pdfs:
        with PdfDocument(pdf) as doc:
            layout = analyze_document(doc)
            tables = [t for t in extract_tables(layout, locate(doc, layout), doc)
                      if t.status == "ok"]
        used = False
        for t in tables:
            vs = variants(t, rng)
            avg_testable = False
            for kind, table, note in vs:
                used = True
                if table is None:
                    res.untestable[kind] = res.untestable.get(kind, 0) + 1
                    continue
                if kind == "avg_row" and not avg_testable:
                    res.untestable[kind] = res.untestable.get(kind, 0) + 1
                    continue
                found = [f for f in _run_all(pdf.stem, table)
                         if not f.detector.startswith(IGNORED)]
                if kind == "clean" and note.startswith("with"):
                    avg_testable = _tested(pdf.stem, table, EXPECTED["avg_row"])
                if kind == "clean":
                    res.clean += 1
                    if found:
                        res.clean_flagged += 1
                        for f in found:
                            det = f.detector.rsplit(".v", 1)[0]
                            res.flagged_by[det] = res.flagged_by.get(det, 0) + 1
                    continue
                res.injected[kind] = res.injected.get(kind, 0) + 1
                if any(f.detector.startswith(EXPECTED[kind]) for f in found):
                    res.caught[kind] = res.caught.get(kind, 0) + 1
                else:
                    res.misses.append(f"{pdf.stem} {t.id}: {kind} — {note}")
            if vs:
                res.tables_used += 1
        res.papers += used
    return res


def report(res: Result) -> str:
    lines = [f"{res.papers} paper(s), {res.tables_used} table(s) with ≥{MIN_ROWS} numeric rows",
             "", "type      caught / planted"]
    for k in EXPECTED:
        lines.append(f"{k:<9} {res.caught.get(k, 0):>4} / {res.injected.get(k, 0)}"
                     f"   (not testable: {res.untestable.get(k, 0)})")
    lines.append(f"clean variants with any open finding: {res.clean_flagged} / {res.clean}")
    if res.flagged_by:
        lines.append("  by: " + ", ".join(f"{k} {v}" for k, v in sorted(res.flagged_by.items())))
    if res.misses:
        lines += ["", "misses:"] + [f"  {m}" for m in res.misses[:30]]
    return "\n".join(lines)
