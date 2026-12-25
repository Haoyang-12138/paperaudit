"""Issue #36: a printed bound or approximation is not an equality (text and table paths)."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent.evidence import AgentIssue, NumberCheck, qualifier_of, verify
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
    _write_pdf(pdf, _paper("Synthetic bound study", "10.5555/bound", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "a", evidence=False)
    return Toolbox({"a": PaperHandle.from_run("a", tmp_path / "a")}, tmp_path / "inv" / "log.jsonl")


def _ids(tb: Toolbox) -> dict[tuple[str, str], str]:
    cells = tb.call("get_table", paper="a", table="Table 1")["cells"]
    return {(c["row"], c["col"][:5]): c["value_id"] for c in cells}


def _set(tb: Toolbox, vid: str, raw: str, parsed: str) -> None:
    with sqlite3.connect(tb.papers["a"].run_dir / "ledger.sqlite") as c:
        c.execute('UPDATE "values" SET raw=?, parsed=?, status=? WHERE id=?',
                  (raw, parsed, "ok", vid))


def _check(tb: Toolbox, n: NumberCheck) -> tuple[Any, list[str]]:
    return verify(AgentIssue(paper="a", title="t", claim="c", numbers=[n],
                             proposed_severity=Severity.major), tb)


def _text(tb: Toolbox, monkeypatch: pytest.MonkeyPatch, text: str, operand: str,
          stated: str) -> tuple[Any, list[str]]:
    monkeypatch.setattr(tb, "full_text", lambda paper: text)
    vid = _ids(tb)[("Baseline", "Set A")]
    _set(tb, vid, operand, operand)
    return _check(tb, NumberCheck(paper="a", expr="x", stated=stated, inputs={"x": vid}))


@pytest.mark.parametrize("text", ["The result is < 1.00 V.", "The result is ≤ 1.00 V.",
                                  "The result is less than 1.00 V.",
                                  "The result is at most 1.00 V."])
def test_text_upper_bound_satisfied_is_not_a_mismatch(tb: Toolbox,
                                                      monkeypatch: pytest.MonkeyPatch,
                                                      text: str) -> None:
    f, notes = _text(tb, monkeypatch, text, "0.5", "1.00")
    assert f is None and any("satisfies the printed bound" in x for x in notes), notes


def test_text_lower_bound_and_violations(tb: Toolbox, monkeypatch: pytest.MonkeyPatch) -> None:
    f, _ = _text(tb, monkeypatch, "The gain is > 1.00 here.", "2.5", "1.00")
    assert f is None
    f, _ = _text(tb, monkeypatch, "The result is < 1.00 V.", "1.50", "1.00")   # violates
    assert f is not None and f.severity == Severity.major
    f, _ = _text(tb, monkeypatch, "The gain is at least 1.00 here.", "0.50", "1.00")
    assert f is not None


@pytest.mark.parametrize("text", ["The result is about 1.00 V.", "The result is ~1.00 V.",
                                  "The result is 1.00 ± 0.05 V."])
def test_text_approximation_or_uncertainty_is_a_lead(tb: Toolbox,
                                                     monkeypatch: pytest.MonkeyPatch,
                                                     text: str) -> None:
    f, notes = _text(tb, monkeypatch, text, "0.5", "1.00")
    assert f is None and any("not an exact value" in x for x in notes), notes


def test_exact_text_mismatch_still_found(tb: Toolbox, monkeypatch: pytest.MonkeyPatch) -> None:
    f, _ = _text(tb, monkeypatch, "The result is 1.00 V.", "0.5", "1.00")
    assert f is not None and f.severity == Severity.major


def test_table_bound_target(tb: Toolbox) -> None:
    vid = _ids(tb)
    _set(tb, vid[("Baseline", "Set A")], "0.50", "0.50")
    for raw, ok in (("<1.00", True), ("≤1.00", True), (">0.20", True), ("<0.30", False)):
        _set(tb, vid[("Average", "Set A")], raw, raw.lstrip("<>≤≥"))
        f, notes = _check(tb, NumberCheck(paper="a", expr="x", stated=raw,
                                          stated_value_id=vid[("Average", "Set A")],
                                          inputs={"x": vid[("Baseline", "Set A")]}))
        assert (f is None) == ok, (raw, notes)


def test_table_qualified_operand_is_a_lead(tb: Toolbox) -> None:
    vid = _ids(tb)
    _set(tb, vid[("Average", "Set A")], "1.00", "1.00")
    _set(tb, vid[("Baseline", "Set A")], "<0.50", "0.50")
    f, notes = _check(tb, NumberCheck(paper="a", expr="x", stated="1.00",
                                      stated_value_id=vid[("Average", "Set A")],
                                      inputs={"x": vid[("Baseline", "Set A")]}))
    assert f is None and any("not an exact value" in x for x in notes)


def test_qualifier_words() -> None:
    assert qualifier_of("is < ") == "lt" and qualifier_of("below ") == "lt"
    assert qualifier_of("at least ") == "ge" and qualifier_of("roughly ") == "approx"
    assert qualifier_of("was ", " ± 0.1") == "pm" and qualifier_of("was ") is None


@pytest.mark.parametrize("text,operand,violates", [
    ("The result is not less than 1.00 V.", "2.0", False),
    ("The result is not less than 1.00 V.", "0.5", True),
    ("The result is no less than 1.00 V.", "0.5", True),
    ("The result is not more than 1.00 V.", "0.5", False),
    ("The result is no more than 1.00 V.", "2.0", True),
])
def test_negated_bounds(tb: Toolbox, monkeypatch: pytest.MonkeyPatch, text: str, operand: str,
                        violates: bool) -> None:
    f, notes = _text(tb, monkeypatch, text, operand, "1.00")
    assert (f is not None) == violates, notes
    if f is not None:
        rel = [e["relation"] for e in f.extra["evidence"] if e.get("kind") == "number"]
        expected = "≥" if "less than" in text else "≤"
        assert rel == [expected]


@pytest.mark.parametrize("text", ["The result is 1.00(50) V.", "The result is 1.00 V ± 0.05 V.",
                                  "The result is not at most 1.00 V."])
def test_uncertainty_forms_and_unreadable_negation_are_leads(tb: Toolbox,
                                                             monkeypatch: pytest.MonkeyPatch,
                                                             text: str) -> None:
    f, notes = _text(tb, monkeypatch, text, "0.5", "1.00")
    assert f is None and any("not an exact value" in x for x in notes), notes
