"""Scripted stand-ins for an agent: read the one-page synthetic papers in full (the page and
its table), the scope a pass must cover before it can be complete."""
from __future__ import annotations

from typing import Any


def next_read(user: str, paper: str) -> dict[str, Any] | None:
    if "read_page(" not in user:
        return {"action": "call", "tool": "read_page", "args": {"paper": paper, "page": 1}}
    if "get_table(" not in user:
        return {"action": "call", "tool": "get_table",
                "args": {"paper": paper, "table": "Table 1"}}
    return None
