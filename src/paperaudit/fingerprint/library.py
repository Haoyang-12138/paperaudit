"""Library-wide fingerprint index (FP-01): table rows, rare numbers and image pixel hashes of
every paper audited before, kept in one SQLite file so that a new paper set is also compared with papers outside it.

Within a paper set every pair is compared in full (``corpus.compare``). The library holds only
the exact fingerprints (row vectors, numbers printed with ≥ 4 significant digits, pixel
hashes), so a match
against it is a lead: the reused paper is named, and the agent or the user adds it to the set
for a full comparison. Rules:

* rows equal to a library paper's row are reported (rows found in three or more library papers
  are shared baselines copied from a common source and are not reported, only counted);
* three or more shared rare numbers are reported when the format-by-format chance of that many
  coincidences is below ``CHANCE_P`` (the same test as within a set);
* pixel-identical experimental images (same pixel hash) are reported; perceptual-hash
  neighbours are not searched library-wide (that did not pay across unrelated papers, see
  ``corpus.compare_images``), and an image found in three or more library papers is page
  furniture;
* a paper is never compared with itself (same document hash) or with another copy of the same
  DOI.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models import Anchor, Category, Finding, IntentTag, PQuestions, Severity, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (sha TEXT PRIMARY KEY, name TEXT, title TEXT, doi TEXT,
                                   added TEXT);
CREATE TABLE IF NOT EXISTS rows (sha TEXT, vec TEXT, tid TEXT, rkey TEXT, page INTEGER);
CREATE TABLE IF NOT EXISTS numbers (sha TEXT, raw TEXT, locator TEXT, page INTEGER);
CREATE TABLE IF NOT EXISTS images (sha TEXT, pixels TEXT, iid TEXT, page INTEGER);
CREATE INDEX IF NOT EXISTS rows_vec ON rows(vec);
CREATE INDEX IF NOT EXISTS images_pixels ON images(pixels);
CREATE INDEX IF NOT EXISTS numbers_raw ON numbers(raw);
"""
COMMON_ROW = 3


def open_library(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.executescript(SCHEMA)
    return conn


def _sha(p: Any) -> str:
    return str(p.doc_id)


def add(conn: sqlite3.Connection, p: Any) -> None:
    """Store (or replace) one paper's fingerprints."""
    sha = _sha(p)
    for t in ("papers", "rows", "numbers", "images"):
        conn.execute(f"DELETE FROM {t} WHERE sha = ?", (sha,))
    conn.execute("INSERT INTO papers VALUES (?,?,?,?,?)",
                 (sha, p.name, p.title, (p.doi or "").lower() or None,
                  datetime.now(UTC).isoformat()))
    conn.executemany("INSERT INTO rows VALUES (?,?,?,?,?)",
                     [(sha, json.dumps(list(vec)), tid, key, page)
                      for vec, tid, key, page in p.rows])
    conn.executemany("INSERT INTO numbers VALUES (?,?,?,?)",
                     [(sha, raw, locs[0][0] if locs else "", locs[0][1] if locs else None)
                      for raw, locs in p.numbers.items()])
    conn.executemany("INSERT INTO images VALUES (?,?,?,?)",
                     [(sha, px, iid, page) for iid, page, px, _ in _image_list(p) if px])
    conn.commit()


def _image_list(p: Any) -> list[tuple[str, int | None, str | None, int | None]]:
    if not hasattr(p, "res"):
        return list(getattr(p, "images", []))
    from .corpus import _images

    return _images(p)


def size(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM papers").fetchone()[0])


def _finding(p: Any, other: dict[str, Any], observed: str, anchors: list[Anchor],
             kind: str, extra: dict[str, Any]) -> Finding:
    return Finding(
        finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=p.doc_id, category=Category.data_reuse,
        status=Status.candidate, severity=Severity.minor,
        detector=f"fingerprint.library_{kind}.v1", anchors=anchors, observed=observed,
        expected="different papers report different measurements unless the reuse is disclosed",
        p_questions=PQuestions(disclosed=None, identity_consistent=None, role=None),
        intent_tags=[IntentTag.R],
        benign_explanations_tried=["shared baseline rows (in ≥3 library papers) skipped",
                                   "same document and same DOI skipped"],
        missing=[f"add {other['name']} to the paper set for a full comparison",
                 "is the library paper cited at this point?"],
        extra={"library_paper": other, **extra})


def lookup(conn: sqlite3.Connection, p: Any, exclude: set[str] | None = None) -> list[Finding]:
    """Matches of one paper against the library (papers in ``exclude`` — hashes of the
    current set — are skipped: the set comparison already covers them)."""
    from .corpus import CHANCE_P, chance_of_shared

    skip = set(exclude or ()) | {_sha(p)}
    doi = (p.doi or "").lower()
    meta = {r[0]: {"sha": r[0], "name": r[1], "title": r[2], "doi": r[3]}
            for r in conn.execute("SELECT sha, name, title, doi FROM papers")}
    skip |= {s for s, m in meta.items() if doi and m["doi"] == doi}
    out: list[Finding] = []
    matched: dict[str, set[str]] = defaultdict(set)
    for vec, tid, key, page in p.rows:
        hits = conn.execute("SELECT sha, tid, rkey, page FROM rows WHERE vec = ?",
                            (json.dumps(list(vec)),)).fetchall()
        holders = {h[0] for h in hits}
        if len(holders) >= COMMON_ROW:
            continue
        for sha, tid_b, key_b, page_b in hits:
            if sha in skip:
                continue
            matched[sha].update(vec)
            other = meta[sha]
            out.append(_finding(
                p, other, f"{p.name} {tid} row {key!r} = library paper {other['name']} "
                f"{tid_b} row {key_b!r}: {' '.join(vec)}",
                [Anchor(doc_id=p.doc_id, page=page, locator=f"{tid}, row {key!r}",
                        verbatim=key)], "rows",
                {"values": list(vec), "library_locator": f"{tid_b}, row {key_b!r}",
                 "library_page": page_b}))
    for iid, page, px, _ in _image_list(p):
        if not px:
            continue
        hits = conn.execute("SELECT sha, iid, page FROM images WHERE pixels = ?",
                            (px,)).fetchall()
        if len({h[0] for h in hits}) >= COMMON_ROW:
            continue
        for sha, iid_b, page_b in hits:
            if sha in skip:
                continue
            other = meta[sha]
            out.append(_finding(
                p, other, f"{p.name} image {iid.split(':')[-1]} has the same pixels as library "
                f"paper {other['name']} image {iid_b.split(':')[-1]}",
                [Anchor(doc_id=p.doc_id, page=page, locator=f"image {iid}", verbatim="")],
                "images", {"pixels": px, "library_locator": f"image {iid_b}",
                           "library_page": page_b}))
    mine = set(p.numbers)
    if mine:
        by_sha: dict[str, dict[str, list[tuple[str, int | None]]]] = defaultdict(dict)
        marks = ",".join("?" * len(mine))
        shared_rows = conn.execute(
            f"SELECT DISTINCT sha FROM numbers WHERE raw IN ({marks})",
            tuple(mine)).fetchall()
        for (sha,) in shared_rows:
            if sha in skip:
                continue
            for raw, loc, page in conn.execute(
                    "SELECT raw, locator, page FROM numbers WHERE sha = ?", (sha,)):
                by_sha[sha][raw] = [(loc, page)]
        for sha, nums in by_sha.items():
            shared = sorted(mine & set(nums) - matched[sha])
            lam, chance = chance_of_shared(p.numbers, nums, matched[sha], len(shared))
            if len(shared) >= 3 and chance < CHANCE_P:
                other = meta[sha]
                first = p.numbers[shared[0]][0]
                out.append(_finding(
                    p, other, f"{p.name} shares {len(shared)} numbers printed with ≥4 "
                    f"significant digits with library paper {other['name']}: "
                    f"{', '.join(shared[:12])} (about {lam:.2g} expected by chance; "
                    f"probability of {len(shared)} or more {chance:.1g})",
                    [Anchor(doc_id=p.doc_id, locator=first[0], page=first[1],
                            verbatim=shared[0])], "numbers",
                    {"shared": shared, "expected_by_chance": lam, "p_chance": chance}))
    return out
