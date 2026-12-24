"""Append-only audit logs (design.md §4 M11)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

LOG_FILES = {
    "DetectorRun": "audit_run.jsonl",
    "ExpansionEdge": "expansion_edge.jsonl",
    "ReviewDecision": "review_decision.jsonl",
    "AuditEvent": "audit_event.jsonl",
}


class AuditEvent(BaseModel):
    """A downgrade or withdrawal, so a reviewer can see what was removed or capped and why:
    ``issue_rejected`` (an agent issue failed evidence verification), ``severity_capped``
    (the evidence did not support the proposed severity), ``contested`` (the refuter found a
    benign explanation) or ``withdrawn`` (a person marked a finding false positive)."""

    kind: str
    paper: str | None = None
    finding_id: str | None = None
    detail: str = ""
    at: str = ""


def event(log_dir: str | Path, kind: str, detail: str, paper: str | None = None,
          finding_id: str | None = None) -> Path:
    from datetime import UTC, datetime

    return append(log_dir, AuditEvent(kind=kind, paper=paper, finding_id=finding_id,
                                      detail=detail[:500], at=datetime.now(UTC).isoformat()))


def append(case_dir: str | Path, record: BaseModel) -> Path:
    name = LOG_FILES.get(type(record).__name__, "misc.jsonl")
    path = Path(case_dir) / "logs" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json(exclude={"findings"}) + "\n")
    return path
