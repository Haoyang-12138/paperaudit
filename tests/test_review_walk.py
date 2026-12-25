"""review walk: interactive triage writes decisions that the next run applies."""
from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from paperaudit.cli import main


def _findings(d: Path) -> None:
    fs = [{"finding_id": f"F-{i}", "severity": "minor", "detector": "x.v1", "status": "candidate",
           "observed": f"observation {i}", "expected": "e", "anchors": [{"page": 2,
           "locator": "Table 1", "verbatim": "1.23"}], "benign_explanations_tried": ["b"],
           "missing": ["m"]} for i in range(3)]
    fs.append({**fs[0], "finding_id": "F-done", "human_review": {"decision": "confirmed"}})
    (d / "findings.json").write_text(json.dumps(fs), "utf-8")


def test_walk_records_decisions_and_skips(tmp_path: Path) -> None:
    _findings(tmp_path)
    r = CliRunner().invoke(main, ["review", "walk", str(tmp_path)], input="c\nf\nnot real\ns\n")
    assert r.exit_code == 0, r.output
    lines = [json.loads(x) for x in (tmp_path / "review_decision.jsonl").read_text().splitlines()]
    assert [(x["finding"], x["decision"]) for x in lines] == [("F-0", "confirmed"),
                                                             ("F-1", "false_positive")]
    assert lines[1]["note"] == "not real" and "[1/3]" in r.output   # decided one left out


def test_walk_quits(tmp_path: Path) -> None:
    _findings(tmp_path)
    r = CliRunner().invoke(main, ["review", "walk", str(tmp_path)], input="q\n")
    assert r.exit_code == 0 and not (tmp_path / "review_decision.jsonl").exists()
