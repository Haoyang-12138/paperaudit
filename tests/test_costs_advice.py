from __future__ import annotations

import json
from pathlib import Path

from paperaudit.eval.costs import advice, collect, expand


def _run(d: Path, rows: list[dict[str, object]]) -> None:
    (d / "logs").mkdir(parents=True)
    (d / "logs" / "audit_run.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows), "utf-8")


def test_folder_of_runs_and_advice(tmp_path: Path) -> None:
    for k in range(6):
        _run(tmp_path / "batch" / f"r{k}", [
            {"detector": "a.never", "result": "not_run",
             "coverage_limit": "nothing testable; tables"},
            {"detector": "b.slow", "result": "ran", "duration_ms": 9000, "n_tested": 3},
            {"detector": "c.fine", "result": "ran", "duration_ms": 10, "n_tested": 4}])
    runs = expand([tmp_path / "batch"])
    assert len(runs) == 6
    hints = advice(collect(runs))
    assert any(h.startswith("a.never: never ran in 6 runs") and "(nothing testable; tables)" in h
               for h in hints)
    assert any(h.startswith("b.slow: 9.0 s per run") for h in hints)
    assert not any(h.startswith("c.fine") for h in hints)


def test_no_advice_on_few_runs(tmp_path: Path) -> None:
    _run(tmp_path / "r", [{"detector": "a.never", "result": "not_run"}])
    assert advice(collect(expand([tmp_path / "r"]))) == []


def test_corpus_idle_section(tmp_path: Path) -> None:
    from paperaudit.fingerprint.corpus import idle_section

    _run(tmp_path / "a", [{"detector": "x.idle", "result": "not_run"},
                          {"detector": "y.used", "result": "ran"}])
    _run(tmp_path / "b", [{"detector": "x.idle", "result": "not_run"},
                          {"detector": "y.used", "result": "not_run"}])
    text = "\n".join(idle_section([tmp_path / "a", tmp_path / "b"]))
    assert "`x.idle`" in text and "y.used" not in text
    assert idle_section([tmp_path / "missing"]) == []


def test_common_numbers_include_constants_in_scientific_notation() -> None:
    from paperaudit.fingerprint.corpus import common_number

    for raw in ("6.626e-34", "6.626×10^-34", "1.5406", "632.8", "8.617E-5", "9.81"):
        assert common_number(raw), raw
    for raw in ("6.627e-34", "1.5419", "632.7", "33.142"):
        assert not common_number(raw), raw
