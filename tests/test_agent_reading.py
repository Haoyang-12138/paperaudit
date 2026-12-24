"""Issue #36: the model must see what it claims to read — chunked text, no silent clipping,
real image payloads (or an explicit 'not seen')."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.agent import tools as tools_mod
from paperaudit.agent.coverage import coverage
from paperaudit.agent.loop import _history, provider_step, run_loop
from paperaudit.agent.tools import PaperHandle, Toolbox
from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.pipeline import run_pdf

ROWS = [("Baseline", ["-10.112", "-12.407", "-15.993"]),
        ("Proposed", ["-31.427", "-44.183", "-52.906"]),
        ("Average", ["-20.770", "-28.295", "-37.000"])]


@pytest.fixture
def tb(tmp_path: Path) -> Toolbox:
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, _paper("Synthetic reading study", "10.5555/read", "alloy 5083", ROWS,
                           FILLER_REFS))
    run_pdf(pdf, tmp_path / "a", evidence=False)
    return Toolbox({"a": PaperHandle.from_run("a", tmp_path / "a")}, tmp_path / "inv" / "log.jsonl")


def test_end_of_a_long_page_is_reachable(tb: Toolbox) -> None:
    tb._text[("a", 1)] = "filler sentence. " * 800 + "The anomaly 9.991 is at the very end."
    first = tb.call("read_page", paper="a", page=1)
    assert first["next_offset"] is not None and "9.991" not in first["text"]
    second = tb.call("read_page", paper="a", page=1, offset=first["next_offset"])
    while second["next_offset"] is not None:
        second = tb.call("read_page", paper="a", page=1, offset=second["next_offset"])
    assert "9.991" in second["text"]
    c = coverage(tb.log_path.parent, tb)["a"]
    assert c["pages_read"] == [1]                       # read to the end


def test_partly_read_page_is_not_counted(tb: Toolbox) -> None:
    tb._text[("a", 1)] = "x " * 5000
    tb.call("read_page", paper="a", page=1)
    c = coverage(tb.log_path.parent, tb)["a"]
    assert c["pages_read"] == [] and c["pages_partly_read"] == [1]


def test_table_cells_come_in_chunks(tb: Toolbox, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools_mod, "MAX_CELLS", 4)
    seen, off = [], 0
    while off is not None:
        r = tb.call("get_table", paper="a", table="Table 1", offset=off)
        seen += [c["raw"] for c in r["cells"]]
        off = r["next_offset"]
    assert seen[-1] == "-37.000" and len(seen) == r["n_cells"] == 9


def test_history_marks_shortening_never_silent() -> None:
    long = "R " + "y" * 20000
    h = _history(["old " + "z" * 2000, long])
    assert "shortened here: 600 of" in h and "shortened here: 12000 of" in h
    assert _history(["short"]) == "short"


class _Prov:
    def __init__(self, name: str) -> None:
        self.name, self.model, self.images = name, "m", []

    def complete_json(self, system: str, user: str, schema: dict, images: Any = None) -> dict:
        self.images.append(images)
        if "render_page(" not in user:
            return {"action": "call", "tool": "render_page", "args": {"paper": "a", "page": 1}}
        return {"action": "done"}


def test_images_reach_a_vision_provider(tb: Toolbox) -> None:
    prov = _Prov("anthropic")
    run_loop(tb, "a", provider_step(prov), kind="screen")
    assert prov.images[0] is None
    sent = prov.images[1]
    assert sent and Path(sent[0]).exists() and sent[0].endswith(".png")
    assert coverage(tb.log_path.parent, tb)["a"]["pages_read"] == [1]


def test_without_vision_the_image_is_reported_unseen(tb: Toolbox) -> None:
    prov = _Prov("scripted")
    run_loop(tb, "a", provider_step(prov), kind="screen")
    assert all(i is None for i in prov.images)
    r = next(x for x in tb.results.values() if x["tool"] == "render_page")["result"]
    assert r["vision"] is False and "not seen" in r["note"]
    assert coverage(tb.log_path.parent, tb)["a"]["pages_read"] == []   # not counted as read


# ── #36 residuals: complete numeric tokens; delivered ranges ──────────────────────────────

def _printed(tb: Toolbox, text: str, stated: str) -> str | None:
    from paperaudit.agent.evidence import NumberCheck, printed_value

    tb._text[("a", 1)] = text
    raw, _ = printed_value(tb, NumberCheck(paper="a", expr="x", inputs={}, stated=stated))
    return raw


@pytest.mark.parametrize("text,stated", [
    ("Measured 12.34 V", "12"), ("Measured -5.00 V", "5.00"), ("Measured 1.2e-3 V", "1.2"),
    ("Measured 1.2e-3 V", "1.2e-30"), ("Measured 3.0E+12 Hz", "3.0E+1"), ("v1.25 build", "1.25"),
    ("Measured 1,234.5 m", "234.5")])
def test_parts_of_numbers_are_not_printed_values(tb: Toolbox, text: str, stated: str) -> None:
    assert _printed(tb, text, stated) is None


@pytest.mark.parametrize("text,stated,raw", [
    ("Measured 12.34 V", "12.34", "12.34"), ("Measured -5.00 V", "-5.00", "-5.00"),
    ("Measured −5.00 V", "-5.00", "−5.00"), ("Measured 1.2e-3 V", "1.2e-3", "1.2e-3"),
    ("value 3.0E+12 Hz", "3.0E+12", "3.0E+12"), ("value 6.5e-11 s", "6.5e-11", "6.5e-11"),
    ("total 1,234.5 m", "1234.5", "1,234.5"), ("in 2024.", "2024", "2024")])
def test_complete_tokens_are_printed_values(tb: Toolbox, text: str, stated: str, raw: str) -> None:
    assert _printed(tb, text, stated) == raw


def test_half_unit_scientific() -> None:
    from decimal import Decimal

    from paperaudit.agent.evidence import _half_unit

    assert _half_unit("1.2e-3") == Decimal("0.00005")
    assert _half_unit("1.25E-12") == Decimal("5E-15")
    assert _half_unit("12.50E+2") == Decimal("0.5") and _half_unit("-5.00") == Decimal("0.005")


def test_truncated_stated_value_cannot_become_major(tb: Toolbox) -> None:
    from paperaudit.agent.evidence import AgentIssue, NumberCheck, verify
    from paperaudit.models import Severity

    cells = tb.call("get_table", paper="a", table="Table 1")["cells"]
    vid = {(c["row"], c["col"][:5]): c["value_id"] for c in cells}
    # the paper prints -37.000; the agent states 37.000 (unsigned) and 37 (truncated)
    for stated in ("37.000", "37", "-37"):
        n = NumberCheck(paper="a", expr="(x + y) / 2", stated=stated,
                        inputs={"x": vid[("Baseline", "Set C")], "y": vid[("Proposed", "Set C")]})
        f, notes = verify(AgentIssue(paper="a", title="t", claim="c", numbers=[n],
                                     proposed_severity=Severity.major), tb)
        assert f is None and any("not printed as a complete number" in x for x in notes), stated


def test_tail_only_or_empty_reads_never_count(tb: Toolbox) -> None:
    tb._text[("a", 1)] = "y" * 12000
    tail = tb.call("read_page", paper="a", page=1, offset=11999)
    assert len(tail["text"]) == 1
    for off in (12000, 99999, -1):
        assert "error" in tb.call("read_page", paper="a", page=1, offset=off)
    c = coverage(tb.log_path.parent, tb)["a"]
    assert c["pages_read"] == [] and not c["complete"]


def test_out_of_order_chunks_count_once(tb: Toolbox) -> None:
    tb._text[("a", 1)] = "y" * 13000
    for off in (12000, 6000, 6000, 0):           # out of order, with a duplicate
        tb.call("read_page", paper="a", page=1, offset=off)
    c = coverage(tb.log_path.parent, tb)["a"]
    assert c["pages_read"] == [1] and not c["complete"]       # Table 1 not opened yet
    tb.call("get_table", paper="a", table="Table 1")
    assert coverage(tb.log_path.parent, tb)["a"]["complete"]


def test_gap_in_chunks_is_not_read(tb: Toolbox) -> None:
    tb._text[("a", 1)] = "y" * 13000
    for off in (0, 12000):                         # 6000–12000 never delivered
        tb.call("read_page", paper="a", page=1, offset=off)
    assert coverage(tb.log_path.parent, tb)["a"]["pages_read"] == []


def test_textless_page_is_not_read_by_an_empty_text_read(tb: Toolbox) -> None:
    tb._text[("a", 1)] = ""                         # a scanned page: no text layer
    r = tb.call("read_page", paper="a", page=1)
    assert r["total_chars"] == 0
    tb.call("get_table", paper="a", table="Table 1")
    c = coverage(tb.log_path.parent, tb)["a"]
    assert c["pages_read"] == [] and c["pages_without_text"] == [1] and not c["complete"]


def test_hosted_render_is_not_delivery(tb: Toolbox) -> None:
    tb.call("render_page", paper="a", page=1)       # hosted: vision unknown
    assert coverage(tb.log_path.parent, tb)["a"]["pages_read"] == []
