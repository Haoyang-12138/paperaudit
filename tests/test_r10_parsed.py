"""Issue #36 residuals: verification uses the ledger's parsed reading (decimal comma,
exponents), coverage counts only what the model was shown in full, and the input key covers
every column the tools consume."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent import tools as tools_mod
from paperaudit.agent.coverage import coverage
from paperaudit.agent.evidence import AgentIssue, NumberCheck, verify
from paperaudit.agent.loop import run_loop
from paperaudit.agent.orchestrate import ledger_digest
from paperaudit.agent.tools import PaperHandle, Toolbox
from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.models import Severity
from paperaudit.pipeline import run_pdf

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-37.000"])]


@pytest.fixture
def tb(tmp_path: Path) -> Toolbox:
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, _paper("Synthetic parsing study", "10.5555/parse", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "a", evidence=False)
    return Toolbox({"a": PaperHandle.from_run("a", tmp_path / "a")}, tmp_path / "inv" / "log.jsonl")


def _ids(tb: Toolbox) -> dict[tuple[str, str], str]:
    cells = tb.call("get_table", paper="a", table="Table 1")["cells"]
    return {(c["row"], c["col"][:5]): c["value_id"] for c in cells}


def _set(tb: Toolbox, vid: str, raw: str, parsed: str) -> None:
    with sqlite3.connect(tb.papers["a"].run_dir / "ledger.sqlite") as c:
        c.execute('UPDATE "values" SET raw=?, parsed=? WHERE id=?', (raw, parsed, vid))


def _check(tb: Toolbox, vid: dict[tuple[str, str], str], stated: str) -> tuple[object, list[str]]:
    n = NumberCheck(paper="a", expr="(x + y) / 2", stated=stated,
                    stated_value_id=vid[("Average", "Set C")],
                    inputs={"x": vid[("Baseline", "Set C")], "y": vid[("Proposed", "Set C")]})
    return verify(AgentIssue(paper="a", title="t", claim="c", numbers=[n],
                             proposed_severity=Severity.major), tb)


def test_decimal_comma_correct_value_is_not_a_mismatch(tb: Toolbox) -> None:
    vid = _ids(tb)
    # (-15.993 + -52.906) / 2 = -34.4495; printed with a decimal comma as -34,45
    _set(tb, vid[("Average", "Set C")], "-34,45", "-34.45")
    f, notes = _check(tb, vid, "-34,45")
    assert f is None and any("agrees with the printed" in x for x in notes), notes


def test_decimal_comma_wrong_value_is_still_found(tb: Toolbox) -> None:
    vid = _ids(tb)
    _set(tb, vid[("Average", "Set C")], "-37,00", "-37.00")
    f, _ = _check(tb, vid, "-37,00")
    assert f is not None and f.severity == Severity.major
    ev = [e for e in f.evidence if e.get("kind") == "number"] if hasattr(f, "evidence") else []
    assert not ev or ev[0]["stated_value"] == "-37.00"


def test_thousands_separator_uses_parsed_value(tb: Toolbox) -> None:
    vid = _ids(tb)
    # a cell printed with a thousands separator, parsed by the extractor as 34449.5
    _set(tb, vid[("Average", "Set C")], "-34,449.5", "-34449.5")
    f, _ = _check(tb, vid, "-34,449.5")
    assert f is not None                         # really different: -34.4495 vs -34449.5
    _set(tb, vid[("Average", "Set C")], "-34.4495", "-34.4495")
    f, notes = _check(tb, vid, "-34.4495")
    assert f is None and any("agrees" in x for x in notes)


def test_scientific_cell_precision_comes_from_parsed(tb: Toolbox) -> None:
    vid = _ids(tb)
    _set(tb, vid[("Average", "Set C")], "-3.445×10^1", "-34.45")
    f, notes = _check(tb, vid, "-3.445×10^1")
    assert f is None and any("agrees" in x for x in notes), notes


def test_uncertain_cell_cannot_be_the_stated_value(tb: Toolbox) -> None:
    vid = _ids(tb)
    with sqlite3.connect(tb.papers["a"].run_dir / "ledger.sqlite") as c:
        c.execute('UPDATE "values" SET status=? WHERE id=?',
                  ("extraction_uncertain", vid[("Average", "Set C")]))
    f, notes = _check(tb, vid, "-37.000")
    assert f is None and any("not confirmed" in x for x in notes)


# ── AGT-04: delivery ────────────────────────────────────────────────────────────────────

def test_chunks_are_bounded_by_size(tb: Toolbox, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools_mod, "MAX_CHUNK_CHARS", 300)
    seen, off, calls = [], 0, 0
    while off is not None:
        r = tb.call("get_table", paper="a", table="Table 1", offset=off)
        seen += [c["raw"] for c in r["cells"]]
        off, calls = r["next_offset"], calls + 1
    assert calls > 1 and seen[-1] == "-37.000" and len(seen) == r["n_cells"]
    with pytest.raises(ValueError, match="outside"):
        tb.t_get_table(paper="a", table="Table 1", offset=999)


def _api_read(tb: Toolbox, monkeypatch: pytest.MonkeyPatch, chunk: int, last_full: int) -> bool:
    from paperaudit.agent import loop as loop_mod

    monkeypatch.setattr(tools_mod, "MAX_CHUNK_CHARS", chunk)
    monkeypatch.setattr(loop_mod, "LAST_FULL", last_full)
    state = {"page": False, "off": 0}

    def step(system: str, user: str, schema: object) -> dict[str, object]:
        if not state["page"]:
            state["page"] = True
            return {"action": "call", "tool": "read_page", "args": {"paper": "a", "page": 1}}
        if state["off"] is not None:
            m = [json.loads(x.split(" → ", 1)[1]) for x in user.splitlines()
                 if "get_table(" in x and " → {" in x]
            if m and state["off"] != 0:
                state["off"] = m[-1].get("next_offset")
                if state["off"] is None:
                    return {"action": "done"}
            off = state["off"]
            state["off"] = off if off else 1   # mark that a table call was made
            return {"action": "call", "tool": "get_table",
                    "args": {"paper": "a", "table": "Table 1", "offset": off or 0}}
        return {"action": "done"}

    tb.pass_tag = "deep"
    run_loop(tb, "a", step, kind="deep", max_steps=20)  # type: ignore[arg-type]
    cov = coverage(tb.log_path.parent, tb, ("deep",))
    return bool(cov["a"]["tables_opened"])


def test_clipped_table_result_does_not_count(tb: Toolbox,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    # the model is shown less than a whole chunk: the table is not read, however the loop ends
    assert not _api_read(tb, monkeypatch, chunk=100000, last_full=200)


def test_full_continuations_count(tb: Toolbox, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _api_read(tb, monkeypatch, chunk=7000, last_full=12000)


def test_hosted_results_count_without_delivery_records(tb: Toolbox) -> None:
    tb.call("read_page", paper="a", page=1)
    tb.call("get_table", paper="a", table="Table 1")
    cov = coverage(tb.log_path.parent, tb, ("",))
    assert cov["a"]["tables_opened"]


# ── AGT-06: the key covers what the tools consume ───────────────────────────────────────

def test_parsed_only_change_changes_the_key(tb: Toolbox) -> None:
    db = tb.papers["a"].run_dir / "ledger.sqlite"
    before = ledger_digest(db)
    vid = _ids(tb)[("Average", "Set C")]
    with sqlite3.connect(db) as c:
        c.execute('UPDATE "values" SET parsed=? WHERE id=?', ("-36.000", vid))
    assert ledger_digest(db) != before


def test_curve_calibration_change_changes_the_key(tb: Toolbox) -> None:
    db = tb.papers["a"].run_dir / "ledger.sqlite"
    with sqlite3.connect(db) as c:
        doc = c.execute("SELECT id FROM documents").fetchone()[0]
        c.execute("INSERT INTO curves (id, doc_id, x_scale, y_scale, points_json, source, "
                  "px_resolution_json, status) VALUES ('C1', ?, 'linear', 'linear', '[]', "
                  "'raster', '{\"x\": 0.1}', 'ok')", (doc,))
    before = ledger_digest(db)
    with sqlite3.connect(db) as c:
        c.execute("UPDATE curves SET px_resolution_json='{\"x\": 0.2}' WHERE id='C1'")
    mid = ledger_digest(db)
    with sqlite3.connect(db) as c:
        c.execute("UPDATE curves SET y_scale='log' WHERE id='C1'")
    assert len({before, mid, ledger_digest(db)}) == 3
