"""Identity facts proposed by an agent, verified by code (UND-03), and their use on
cross-paper matches the rules left undetermined (FP-05).

The regex extractor reads distances, temperatures and material grades from captions and from
sentences citing one item. Papers often state the identity elsewhere (methods, a table of
samples), or in words the regexes miss. An agent may propose a fact, but only with a quote:
code checks that the quote is in the paper, names the item, and contains the value. A match
is then re-classified by the same P rules, never by the agent; the finding records that the
identity came from an agent and what it was before.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..llm.tasks import _norm, quote_in
from ..models import PQuestions

KINDS = ("material", "distance", "temperature", "sample", "instrument", "dataset", "date")
ITEM = re.compile(r"\b(Table|Fig(?:ure)?\.?)\s*(S?\d+)", re.IGNORECASE)


def item_key(text: str) -> str | None:
    m = ITEM.search(text or "")
    if not m:
        return None
    return ("Table " if m.group(1).lower().startswith("tab") else "Fig. ") + m.group(2).upper()


def verify_identity(tb: Any, paper: str, item: str, kind: str, value: str, quote: str
                    ) -> tuple[dict[str, Any] | None, str]:
    key = item_key(item)
    if key is None:
        return None, f"item {item!r} is not a figure or table"
    if kind not in KINDS:
        return None, f"kind must be one of {', '.join(KINDS)}"
    if not value.strip() or _norm(value) not in _norm(quote):
        return None, "the value does not appear in the quote"
    if not quote_in(quote, tb.full_text(paper)):
        return None, "quote not found in the paper"
    if item_key(quote) != key and key.split()[-1] not in quote:
        return None, f"the quote does not name {key}"
    return {"paper": paper, "item": key, "kind": kind, "value": value.strip(),
            "quote": quote[:400], "label_source": "agent"}, "verified"


def load(inv: Path) -> list[dict[str, Any]]:
    p = inv / "identities.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else []


def save(inv: Path, rec: dict[str, Any]) -> None:
    recs = [r for r in load(inv) if (r["paper"], r["item"], r["kind"], r["value"])
            != (rec["paper"], rec["item"], rec["kind"], rec["value"])]
    (inv / "identities.json").write_text(json.dumps([*recs, rec], indent=1), "utf-8")


def _same(a: set[str], b: set[str]) -> bool:
    from ..detectors.identity import _overlap

    return _overlap({_norm(x) for x in a}, {_norm(x) for x in b})


def reclassify(cross: list[dict[str, Any]], identities: list[dict[str, Any]],
               names: dict[str, str]) -> list[dict[str, Any]]:
    """Fill ``identity_consistent`` of undetermined matches from verified agent identities.

    ``names`` maps doc ids to paper names. Only matches whose identity the rules could not
    decide are touched; a kind stated by the agent for both items decides it (disjoint values →
    different identity)."""
    facts: dict[tuple[str, str, str], set[str]] = {}
    for r in identities:
        facts.setdefault((r["paper"], r["item"], r["kind"]), set()).add(r["value"])
    out = []
    for f in cross:
        f = json.loads(json.dumps(f))
        pq = f.get("p_questions") or {}
        anchors = f.get("anchors", [])
        if pq.get("identity_consistent") is not None or len(anchors) < 2:
            out.append(f)
            continue
        sides = [(names.get(a.get("doc_id", "")), item_key(a.get("locator", ""))) for a in anchors[:2]]
        if any(n is None or k is None for n, k in sides):
            out.append(f)
            continue
        verdict: bool | None = None
        used: dict[str, Any] = {}
        for kind in KINDS:
            fa = facts.get((sides[0][0], sides[0][1], kind))   # type: ignore[arg-type]
            fb = facts.get((sides[1][0], sides[1][1], kind))   # type: ignore[arg-type]
            if fa and fb:
                same = _same(fa, fb)
                used[kind] = {"a": sorted(fa), "b": sorted(fb), "consistent": same}
                verdict = False if not same else (True if verdict is None else verdict)
        if verdict is not None:
            new = PQuestions.model_validate({**pq, "identity_consistent": verdict})
            cls = new.classify()
            ex = f.setdefault("extra", {})
            ex["reuse_class_before"] = ex.get("reuse_class")
            ex["reuse_class"] = cls.value if cls else None
            ex["identity_from_agent"] = used
            f["p_questions"] = new.model_dump(mode="json")
        out.append(f)
    return out
