"""Issue #36 residuals: a fragment of a scientific number is not a printed value, uncertain
operands make a lead (never strong evidence), and a failed request acknowledges nothing."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent.coverage import pass_complete
from paperaudit.agent.evidence import AgentIssue, NumberCheck, text_numbers, verify
from paperaudit.agent.loop import run_loop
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
    _write_pdf(pdf, _paper("Synthetic fragment study", "10.5555/frag", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "a", evidence=False)
    return Toolbox({"a": PaperHandle.from_run("a", tmp_path / "a")}, tmp_path / "inv" / "log.jsonl")


def _cells(tb: Toolbox) -> dict[tuple[str, str], str]:
    cells = tb.call("get_table", paper="a", table="Table 1")["cells"]
    return {(c["row"], c["col"][:5]): c["value_id"] for c in cells}


def _set(tb: Toolbox, vid: str, parsed: str, status: str = "ok") -> None:
    with sqlite3.connect(tb.papers["a"].run_dir / "ledger.sqlite") as c:
        c.execute('UPDATE "values" SET raw=?, parsed=?, status=? WHERE id=?',
                  (parsed, parsed, status, vid))


def _text_check(tb: Toolbox, monkeypatch: pytest.MonkeyPatch, text: str, operand: str,
                stated: str) -> tuple[Any, list[str]]:
    monkeypatch.setattr(tb, "full_text", lambda paper: text)
    vid = _cells(tb)[("Baseline", "Set A")]
    _set(tb, vid, operand)
    n = NumberCheck(paper="a", expr="x", stated=stated, inputs={"x": vid})
    return verify(AgentIssue(paper="a", title="t", claim="c", numbers=[n],
                             proposed_severity=Severity.major), tb)


@pytest.mark.parametrize("text,stated", [
    ("The result was 10^-13 V.", "10"),
    ("The result was 10^-13 V.", "-13"),
    ("The result was 10**-13 V.", "10"),
    ("The gain was 1.2 × 10^-3 here.", "1.2"),
    ("The gain was 2.5×10⁻³ s here.", "2.5"),
])
def test_fragment_of_scientific_number_is_not_printed(tb: Toolbox,
                                                     monkeypatch: pytest.MonkeyPatch,
                                                     text: str, stated: str) -> None:
    f, notes = _text_check(tb, monkeypatch, text, "1E-13", stated)
    assert f is None and any("not printed as a complete number" in x for x in notes), notes


@pytest.mark.parametrize("text,operand,stated", [
    ("The result was 10^-13 V.", "1E-13", "10^-13"),
    ("The result was 10**-13 V.", "1E-13", "10**-13"),
    ("The gain was 1.2 × 10^-3 here.", "0.0012", "1.2 × 10^-3"),
    ("The offset was -5.00 mm.", "-5.00", "-5.00"),
])
def test_whole_scientific_number_agrees(tb: Toolbox, monkeypatch: pytest.MonkeyPatch,
                                        text: str, operand: str, stated: str) -> None:
    f, notes = _text_check(tb, monkeypatch, text, operand, stated)
    assert f is None and any("agrees" in x for x in notes), notes


def test_signed_decimal_mismatch_is_still_found(tb: Toolbox,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    f, _ = _text_check(tb, monkeypatch, "The offset was -5.00 mm.", "-6.00", "-5.00")
    assert f is not None and f.severity == Severity.major


def test_ambiguous_comma_is_not_a_printed_value(tb: Toolbox,
                                                monkeypatch: pytest.MonkeyPatch) -> None:
    for stated in ("3", "14", "3,14"):
        f, _ = _text_check(tb, monkeypatch, "Values were 3,14 at rest.", "9", stated)
        assert f is None, stated
    assert [t[0] for t in text_numbers("between 3,14 and 2.5")] == ["2.5"]


# ── operands ────────────────────────────────────────────────────────────────────────────

def _cell_check(tb: Toolbox) -> tuple[Any, list[str]]:
    vid = _cells(tb)
    n = NumberCheck(paper="a", expr="x", stated="1.00", stated_value_id=vid[("Average", "Set A")],
                    inputs={"x": vid[("Baseline", "Set A")]})
    return verify(AgentIssue(paper="a", title="t", claim="c", numbers=[n],
                             proposed_severity=Severity.major), tb)


def test_uncertain_operand_is_a_lead(tb: Toolbox) -> None:
    vid = _cells(tb)
    _set(tb, vid[("Average", "Set A")], "1.00")
    _set(tb, vid[("Baseline", "Set A")], "9.00", "extraction_uncertain")
    f, notes = _cell_check(tb)
    assert f is None and any("confirmed status" in x for x in notes), notes


def test_uncertain_target_ok_operand_is_a_lead(tb: Toolbox) -> None:
    vid = _cells(tb)
    _set(tb, vid[("Average", "Set A")], "1.00", "extraction_uncertain")
    _set(tb, vid[("Baseline", "Set A")], "9.00")
    f, _ = _cell_check(tb)
    assert f is None


def test_confirmed_operand_allows_mismatch_and_correct_agrees(tb: Toolbox) -> None:
    vid = _cells(tb)
    _set(tb, vid[("Average", "Set A")], "1.00")
    _set(tb, vid[("Baseline", "Set A")], "9.00")     # confirmed after a check
    f, _ = _cell_check(tb)
    assert f is not None and f.severity == Severity.major
    _set(tb, vid[("Baseline", "Set A")], "1.00")
    f, notes = _cell_check(tb)
    assert f is None and any("agrees" in x for x in notes)


# ── delivery across failed requests ─────────────────────────────────────────────────────

def _retry_run(tb: Toolbox, monkeypatch: pytest.MonkeyPatch, fails: int,
               retry_sees_full: bool) -> bool:
    page = "x" * 2500 + " SENTINEL-END"
    monkeypatch.setattr(tb, "page_text", lambda paper, i: page)
    calls = {"n": 0}

    def step(system: str, user: str, schema: object) -> dict[str, object]:
        calls["n"] += 1
        if calls["n"] == 1:
            return {"action": "call", "tool": "read_page", "args": {"paper": "a", "page": 1}}
        if calls["n"] <= 1 + fails:
            if calls["n"] == 2:                    # the full result was in the failed request
                assert "SENTINEL-END" in user
            raise OSError("network")
        if retry_sees_full and "SENTINEL-END" not in user:
            return {"action": "call", "tool": "read_page", "args": {"paper": "a", "page": 1}}
        return {"action": "done"}

    tb.pass_tag = "deep"
    run_loop(tb, "a", step, kind="deep", max_steps=10)  # type: ignore[arg-type]
    ok, _msg = pass_complete(tb.log_path.parent, tb, "deep", "a")
    assert not ok           # the table was never read in this run: never complete
    from paperaudit.agent.coverage import coverage
    cov = coverage(tb.log_path.parent, tb, ("deep",))
    return 1 in cov["a"]["pages_read"]


def test_failed_request_then_truncated_retry_is_not_read(tb: Toolbox,
                                                         monkeypatch: pytest.MonkeyPatch
                                                         ) -> None:
    assert not _retry_run(tb, monkeypatch, fails=1, retry_sees_full=False)


def test_repeated_failures_then_truncated_retry_is_not_read(tb: Toolbox,
                                                            monkeypatch: pytest.MonkeyPatch
                                                            ) -> None:
    assert not _retry_run(tb, monkeypatch, fails=2, retry_sees_full=False)


def test_retry_with_the_full_result_is_read(tb: Toolbox,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    assert _retry_run(tb, monkeypatch, fails=1, retry_sees_full=True)


# ── decimal-comma tables through extract → ledger → verify ──────────────────────────────

COMMA_ROWS = [("Baseline", ["3,14", "2,50", "1,25"]),
              ("Proposed", ["4,86", "3,50", "2,75"]),
              ("Average", ["4,00", "3,00", "2,00"])]


def _comma_tb(tmp_path: Path) -> Toolbox:
    pdf = tmp_path / "c.pdf"
    _write_pdf(pdf, _paper("Synthetic comma study", "10.5555/comma", "alloy 5083", COMMA_ROWS,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "c", evidence=False)
    return Toolbox({"c": PaperHandle.from_run("c", tmp_path / "c")}, tmp_path / "inv" / "l.jsonl")


def test_decimal_comma_table_is_extracted_and_verified(tmp_path: Path) -> None:
    tb = _comma_tb(tmp_path)
    cells = tb.call("get_table", paper="c", table="Table 1")["cells"]
    vid = {(c["row"], c["col"][:5]): c["value_id"] for c in cells}
    raw, value, _half, status = tb.quantity("c", vid[("Baseline", "Set A")])
    assert (raw, str(value), status) == ("3,14", "3.14", "ok")

    def check(target: str) -> tuple[Any, list[str]]:
        n = NumberCheck(paper="c", expr="(x + y) / 2", stated=tb.quantity("c", vid[target])[0],
                        stated_value_id=vid[target],
                        inputs={"x": vid[("Baseline", "Set A")], "y": vid[("Proposed", "Set A")]})
        return verify(AgentIssue(paper="c", title="t", claim="c", numbers=[n],
                                 proposed_severity=Severity.major), tb)

    f, notes = check(("Average", "Set A"))        # (3.14 + 4.86) / 2 = 4.00: correct
    assert f is None and any("agrees" in x for x in notes), notes
    f, _ = check(("Average", "Set B"))            # 3.00 is not (3.14 + 4.86) / 2
    assert f is not None and f.severity == Severity.major


def test_thousands_separator_table_is_not_decimal_comma(tmp_path: Path) -> None:
    pdf = tmp_path / "t.pdf"
    rows = [("Baseline", ["1,234", "2,500", "1,250"]), ("Proposed", ["4,860", "3,500", "2,750"]),
            ("Average", ["3,047", "3,000", "2,000"])]
    _write_pdf(pdf, _paper("Synthetic thousands study", "10.5555/thou", "alloy 5083", rows,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "t", evidence=False)
    tb = Toolbox({"t": PaperHandle.from_run("t", tmp_path / "t")}, tmp_path / "inv" / "l.jsonl")
    cells = tb.call("get_table", paper="t", table="Table 1")["cells"]
    assert tb.quantity("t", cells[0]["value_id"])[1] == 1234
