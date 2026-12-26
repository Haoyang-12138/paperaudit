"""Reference list and citation markers (task PRV-01).

Numbered styles ("[12]" or "12." at the start of an entry) and author-year styles ("Smith, J.,
... (2020)") are parsed. An author-year entry is keyed by first surname and year ("Smith2020",
"Smith2020b" for a second paper that year); citations such as "Smith et al. (2020)" or
"(Smith and Lee, 2019)" resolve to that key only when exactly that key is in the list. Anything
else is reported as unsupported rather than guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..extract.layout import DocumentLayout
from ..extract.tables import Table

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)
_DOI_TAIL = re.compile(r"\s+([^\s\"<>]+)")


def dois_in(text: str) -> list[str]:
    """Every DOI in ``text``, each joined across a line break as in ``doi_in``."""
    out: list[str] = []
    pos = 0
    while True:
        m = DOI_RE.search(text, pos)
        if not m:
            return out
        d = doi_in(text[m.start():])
        if d:
            out.append(d)
        pos = m.end()


def doi_in(text: str) -> str | None:
    """The first DOI in ``text``. A DOI broken at a line end after '-', '/', '.' or '_' (the
    lines of a reference were joined with a space) is joined again: '10.1007/s10800-' +
    '024-02177-x.' → '10.1007/s10800-024-02177-x'. Trailing punctuation is dropped."""
    m = DOI_RE.search(text)
    if not m:
        return None
    doi, end = m.group(0), m.end()
    while doi[-1] in "-/._":
        t = _DOI_TAIL.match(text, end)
        # after a full stop only digits continue a DOI; "10.1/abc. Nature" ends at "abc"
        cont = r"[0-9]" if doi[-1] == "." else r"[0-9A-Za-z(]"
        if not t or not re.match(cont, t.group(1)):
            break
        doi += t.group(1)
        end = t.end()
    return doi.rstrip(".,;)") or None
HEADING_RE = re.compile(r"^\s*(\d+\.?\s*)?(references|bibliography|literature cited)\s*$",
                        re.IGNORECASE)
ENTRY_RE = re.compile(r"^\s*(?:\[(\d{1,3})\]|(\d{1,3})\.)\s+(.*)")
AY_ENTRY_RE = re.compile(
    r"^\s*([A-Z][A-Za-z'\u00C0-\u024F\-]+(?:\s(?:van|von|de|der|da|di|le|la)\s?"
    r"[A-Z]?[A-Za-z'\-]+)?),\s+(?:[A-Z]\.|[A-Z][a-z]+\b)")
AY_YEAR_RE = re.compile(r"\(?\b((?:19|20)\d{2})([a-z])?\b\)?")
AY_CITE_RE = re.compile(
    r"\b([A-Z][A-Za-z'\u00C0-\u024F\-]+)(?:\s+et\s+al\.?|\s+(?:and|&)\s+[A-Z][A-Za-z'\-]+)?"
    r",?\s*\(?((?:19|20)\d{2}[a-z]?)\)?")
MARKER_RE = re.compile(r"\[(\d{1,3}(?:\s*[,–\-]\s*\d{1,3})*)\]")


@dataclass
class RefEntry:
    number: str
    text: str
    doi: str | None = None
    year: str | None = None

    @property
    def first_words(self) -> str:
        return " ".join(self.text.split()[:12])


@dataclass
class ReferenceList:
    entries: dict[str, RefEntry] = field(default_factory=dict)
    style: str = "none"                  # numbered | author_year | unsupported | none
    notes: list[str] = field(default_factory=list)


def parse_references(layout: DocumentLayout) -> ReferenceList:
    lines = [ln.text for p in layout.pages for ln in p.lines]
    start = next((i for i, t in enumerate(lines) if HEADING_RE.match(t)), None)
    out = ReferenceList()
    if start is None:
        out.notes.append("no reference list heading found")
        return out
    current: RefEntry | None = None
    for t in lines[start + 1:]:
        m = ENTRY_RE.match(t)
        if m:
            num = m.group(1) or m.group(2)
            expected = str(len(out.entries) + 1)
            if num == expected or (current is None and num == "1"):
                current = RefEntry(number=num, text=m.group(3))
                out.entries[num] = current
                continue
        if current is not None:
            current.text += " " + t.strip()
    if len(out.entries) < 3:
        ay = _author_year(lines[start + 1:])
        if len(ay) >= 3:
            out.entries, out.style = ay, "author_year"
            for e in ay.values():
                e.doi = doi_in(e.text)
            return out
        out.entries = {}
        out.style = "unsupported"
        out.notes.append("reference list is neither numbered nor in a recognised author-year "
                         "form")
        return out
    out.style = "numbered"
    for e in out.entries.values():
        e.doi = doi_in(e.text)
        y = re.search(r"\b(19|20)\d{2}\b", e.text)
        e.year = y.group(0) if y else None
    return out


def _author_year(lines: list[str]) -> dict[str, RefEntry]:
    """Entries that start with 'Surname, I.' and carry a year; keyed 'Surname<year>[a-z]'."""
    raw: list[list[str]] = []
    for t in lines:
        if AY_ENTRY_RE.match(t) or not raw:
            raw.append([t.strip()])
        else:
            raw[-1].append(t.strip())
    out: dict[str, RefEntry] = {}
    for parts in raw:
        text = " ".join(parts)
        m, y = AY_ENTRY_RE.match(text), AY_YEAR_RE.search(text)
        if not (m and y):
            continue
        base = m.group(1).split()[-1] + y.group(1)
        key = base + (y.group(2) or "")
        if key in out:                      # same surname and year without a letter
            key = base + "abcdefghij"[sum(k.startswith(base) for k in out)]
        out[key] = RefEntry(number=key, text=text, year=y.group(1))
    return out


def author_year_markers(text: str, refs: ReferenceList) -> list[str]:
    """Keys of an author-year list cited in ``text``; unknown names are not guessed."""
    out: list[str] = []
    for m in AY_CITE_RE.finditer(text):
        key = m.group(1) + m.group(2)
        if key in refs.entries and key not in out:
            out.append(key)
    return out


def markers(text: str, refs: ReferenceList | None = None) -> list[str]:
    """References cited in ``text``: numbers ('[3]', '[3, 5]', '[3–5]'), or author-year keys
    when ``refs`` is an author-year list."""
    if refs is not None and refs.style == "author_year":
        return author_year_markers(text, refs)
    out: list[str] = []
    for m in MARKER_RE.finditer(text):
        for part in re.split(r"\s*,\s*", m.group(1)):
            rng = re.split(r"\s*[–\-]\s*", part)
            if len(rng) == 2 and rng[0].isdigit() and rng[1].isdigit() and \
                    int(rng[1]) - int(rng[0]) < 30:
                out.extend(str(i) for i in range(int(rng[0]), int(rng[1]) + 1))
            elif part.strip().isdigit():
                out.append(part.strip())
    return out


@dataclass
class BaselineCitation:
    table: str
    row: str                     # row key (or column key when methods are columns)
    refs: list[str]
    where: str                   # "row" | "column" | "caption" | "text"


def baseline_citations(tables: list[Table], refs: ReferenceList | None = None
                       ) -> list[BaselineCitation]:
    """Table rows/columns that carry a citation marker: results attributed to another paper."""
    out = []
    for t in tables:
        if t.status != "ok":
            continue
        for r in t.rows:
            found = markers(r.key, refs)
            if found:
                out.append(BaselineCitation(t.id, r.key, found, "row"))
        for c in t.columns[1:]:
            found = markers(c, refs)
            if found:
                out.append(BaselineCitation(t.id, c, found, "column"))
    return out


TAKEN = re.compile(
    r"\b(?:taken|adopted|reproduced|quoted|copied|obtained|cited|collected) (?:directly )?from|"
    r"\b(?:are|were|is|was) (?:as )?reported (?:in|by)|\bfrom the original (?:papers?|works?)|"
    r"\bas reported in|\breported results of", re.IGNORECASE)


def text_baseline_citations(text: str, tables: list[Table], refs: ReferenceList | None = None,
                            have: list[BaselineCitation] | None = None
                            ) -> list[BaselineCitation]:
    """Rows attributed in the text: a sentence saying results are taken from / reported in a
    cited work and naming a table row (a method name of at least 3 characters, matched as a
    whole word). Rows whose table cell already carries a marker are left to the table."""
    done = {(c.table, c.row) for c in have or []}
    out: list[BaselineCitation] = []
    keys = [(t.id, r.key) for t in tables if t.status == "ok" for r in t.rows
            if r.key and len(r.key.strip()) >= 3 and re.search(r"[A-Za-z]", r.key)]
    for sent in re.split(r"(?<=[.!?])\s+", (text or "").replace("\n", " ")):
        if not TAKEN.search(sent):
            continue
        found = markers(sent, refs)
        if not found:
            continue
        for tid, key in keys:
            name = re.sub(r"\s*\[[^\]]*\]\s*$", "", key).strip()
            if len(name) < 3 or (tid, key) in done:
                continue
            if re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", sent):
                done.add((tid, key))
                out.append(BaselineCitation(tid, key, found, "text"))
    return out
