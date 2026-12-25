"""Shared-data prior work (PRV-03).

Sentences that say the data, setup, samples or method come from earlier work ("the same
fibre link as in [12]", "data reported in our previous work [7]", "following the procedure of
[3]") point to the papers that must be read to know where the data came from. Those references
are added to the case's wanted list with that reason; their tables join the one-hop
comparison like cited baselines.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .references import ReferenceList

CUE_TEXT = (
    r"(same|identical|previously (?:built|reported|described|developed)|our (?:previous|prior|"
    r"earlier) (?:work|study|paper)s?|data (?:from|reported in|of)|as (?:described|reported|"
    r"detailed) in|following (?:the (?:procedure|method|protocol) (?:of|in))?|adopted from|"
    r"taken from|reproduced from)\b")
SHARED = re.compile(CUE_TEXT + r"[^.]{0,80}?\[\s*(\d+(?:\s*[,–-]\s*\d+)*)\s*\]",
                    re.IGNORECASE)
OBJECT = re.compile(r"setup|system|apparatus|sample|dataset|data|link|fib(?:er|re)|device|"
                    r"measurement|experiment|procedure|method|protocol|model", re.IGNORECASE)


def _expand(spec: str) -> list[str]:
    out: list[str] = []
    for part in re.split(r"\s*,\s*", spec):
        m = re.match(r"(\d+)\s*[–-]\s*(\d+)", part)
        if m and int(m.group(2)) - int(m.group(1)) < 20:
            out += [str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif part.strip().isdigit():
            out.append(part.strip())
    return out


CUE = re.compile(CUE_TEXT, re.IGNORECASE)


def shared_data_refs(text: str, refs: ReferenceList | None = None) -> dict[str, str]:
    """Reference (number, or author-year key) → the sentence that ties this paper's
    data/setup to it."""
    from .references import author_year_markers

    flat = re.sub(r"-\n(?=[a-z])", "", text).replace("\n", " ")
    out: dict[str, str] = {}
    ay = refs is not None and refs.style == "author_year"
    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", flat):
        if not OBJECT.search(s):
            continue
        for m in SHARED.finditer(s):
            for n in _expand(m.group(2)):
                out.setdefault(n, s.strip()[:240])
        if ay and refs is not None:
            for c in CUE.finditer(s):     # the cited work follows the cue within 80 chars
                for key in author_year_markers(s[c.end():c.end() + 80], refs):
                    out.setdefault(key, s.strip()[:240])
    return out
