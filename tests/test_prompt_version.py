"""Prompt versions: equal for one prompt, different when instructions or schema change; the
task id changes with the schema so an old answer of another shape is not reused."""
from __future__ import annotations

from pydantic import BaseModel

from paperaudit.llm.tasks import Task


class A(BaseModel):
    rows: list[str]


class B(BaseModel):
    rows: list[str]
    note: str


def test_prompt_version_and_id() -> None:
    t1 = Task("rows", A, "List the rows.", "excerpt one")
    t2 = Task("rows", A, "List the rows.", "excerpt two")
    assert t1.prompt_version == t2.prompt_version and t1.id != t2.id
    t3 = Task("rows", A, "List every row.", "excerpt one")
    assert t3.prompt_version != t1.prompt_version
    t4 = Task("rows", B, "List the rows.", "excerpt one")
    assert t4.prompt_version != t1.prompt_version and t4.id != t1.id
