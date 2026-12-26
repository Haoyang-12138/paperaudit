"""SQLite ledger (design.md §4 M4)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from importlib import resources
from pathlib import Path

SCHEMA_VERSION = 2
# version → (table, column, type): columns added since the previous version. A column already
# present (a ledger just created from the current schema.sql) is left alone.
MIGRATIONS: dict[int, list[tuple[str, str, str]]] = {
    2: [("curves", "data_nature", "TEXT")],
}


class LedgerVersionError(RuntimeError):
    pass


def open_ledger(path: str | Path) -> sqlite3.Connection:
    """Open (and create if needed) a case ledger. The schema version is kept in SQLite's
    ``user_version``: an older ledger is migrated step by step, a newer one (written by a
    later paperaudit) is refused rather than silently misread."""
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    have = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if have > SCHEMA_VERSION:
        conn.close()
        raise LedgerVersionError(f"{path}: ledger schema version {have} is newer than this "
                                 f"paperaudit supports ({SCHEMA_VERSION}); upgrade paperaudit")
    schema = resources.files("paperaudit.ledger").joinpath("schema.sql").read_text("utf-8")
    conn.executescript(schema)
    for v in range(max(have, 1) + 1, SCHEMA_VERSION + 1):
        for table, column, typ in MIGRATIONS[v]:
            cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {typ}")
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()
    return conn


# ───────────────────────── insert / query API (LED-01/02) ─────────────────────────

def split_locator(locator: str) -> tuple[str | None, str | None, str | None]:
    """'Table 3, row 'Ours', col 'PSNR'' → ('Table 3', 'Ours', 'PSNR')."""
    import re

    m = re.match(r"^(.*?), row (['\"])(.*)\2, col (['\"])(.*)\4$", locator)
    if not m:
        return None, None, None
    return m.group(1), m.group(3), m.group(5)


def insert_document(conn: sqlite3.Connection, doc_id: str, sha: str, source: str, title: str,
                    added_at: str, role: str = "main") -> None:
    conn.execute("INSERT INTO documents (id, role, sha256, source_url, access_status, title, "
                 "added_at) VALUES (?, ?, ?, ?, 'inbox', ?, ?)",
                 (doc_id, role, sha, source, title, added_at))


def insert_values(conn: sqlite3.Connection, doc_id: str, values: list[object]) -> int:
    """Batch-write ledger values. The parsed value is stored as the Decimal's exact string
    (never a float), next to the raw text and its decimals, so it reads back unchanged."""
    import json

    rows = []
    for v in values:
        a = v.anchor  # type: ignore[attr-defined]
        table_id, row_key, col_key = split_locator(a.locator)
        parsed = v.parsed  # type: ignore[attr-defined]
        own = v.is_own_method  # type: ignore[attr-defined]
        rows.append((v.value_id, doc_id, a.page, json.dumps(a.bbox), v.raw,  # type: ignore[attr-defined]
                     None if parsed is None else str(parsed), v.decimals, v.unit,  # type: ignore[attr-defined]
                     table_id, row_key, col_key, v.method, v.dataset, v.metric,  # type: ignore[attr-defined]
                     None if own is None else int(own), v.data_nature.value,  # type: ignore[attr-defined]
                     "pdf_table_v1", v.extraction_status))  # type: ignore[attr-defined]
    conn.executemany(
        'INSERT INTO "values" (id, doc_id, page, bbox_json, raw, parsed, decimals, unit, '
        "table_id, row_key, col_key, method, dataset, metric, is_own_method, data_nature, "
        "extraction_method, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def insert_curves(conn: sqlite3.Connection, doc_id: str, curves: list[object],
                  captions: dict[str, str] | None = None) -> int:
    """Curves with their data nature, read from the figure caption (``captions``: figure id →
    caption); unknown without one."""
    import json

    from ..extract.table_values import curve_nature

    caps = captions or {}
    by_fig: dict[str, set[str]] = {}
    for c in curves:
        by_fig.setdefault(c.figure, set()).add(c.kind)  # type: ignore[attr-defined]
    rows = [(f"{doc_id}:{c.id}", doc_id, c.figure, str(c.panel), c.kind,  # type: ignore[attr-defined]
             c.x_scale, c.y_scale,  # type: ignore[attr-defined]
             json.dumps(c.points if c.points is not None else c.pts_pdf),  # type: ignore[attr-defined]
             str((c.style or {}).get("source", "vector")),  # type: ignore[attr-defined]
             json.dumps({"x": c.x_res, "y": c.y_res}), c.status,  # type: ignore[attr-defined]
             curve_nature(caps.get(c.figure, ""), c.kind,  # type: ignore[attr-defined]
                          by_fig[c.figure]).value)  # type: ignore[attr-defined]
            for c in curves]
    conn.executemany(
        "INSERT INTO curves (id, doc_id, figure, panel, label, x_scale, y_scale, points_json, "
        "source, px_resolution_json, status, data_nature) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        rows)
    return len(rows)


def insert_images(conn: sqlite3.Connection, doc_id: str, images: list[object]) -> int:
    rows = []
    for im in images:
        ph = getattr(im, "phash", None) or {}
        rows.append((f"{doc_id}:{im.id}", doc_id, getattr(im, "page", None),  # type: ignore[attr-defined]
                     str(list(getattr(im, "bbox", ()) or ())), getattr(im, "pixel_sha256", None),
                     format(ph.get("identity", 0), "016x") if isinstance(ph, dict) else None,
                     getattr(im, "hint", None) or getattr(im, "role", None)))
    conn.executemany("INSERT OR REPLACE INTO images (id, doc_id, page, bbox_json, "
                     "sha256_pixels, phash, role) VALUES (?,?,?,?,?,?,?)", rows)
    return len(rows)


def insert_identities(conn: sqlite3.Connection, doc_id: str,
                      facts: list[tuple[str, dict[str, list[str]], str]]) -> int:
    """facts: (source key e.g. 'Fig. 3', {'material': [...], 'distance': [...], ...}, verbatim)."""
    import json

    rows = []
    for i, (src, f, verbatim) in enumerate(facts):
        if not any(f.values()):
            continue
        rows.append((f"{doc_id}:id{i}", doc_id, src, ";".join(f.get("material", [])), None,
                     json.dumps({k: v for k, v in f.items() if k != "material"}), verbatim[:500]))
    conn.executemany("INSERT OR REPLACE INTO identities (id, doc_id, sample, material, "
                     "instrument, condition_json, verbatim) VALUES (?,?,?,?,?,?,?)", rows)
    return len(rows)


def values_in(conn: sqlite3.Connection, table_id: str) -> list[sqlite3.Row]:
    return list(conn.execute('SELECT * FROM "values" WHERE table_id = ? ORDER BY row_key, col_key',
                             (table_id,)))


def curves_of(conn: sqlite3.Connection, figure: str) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM curves WHERE figure = ? ORDER BY panel, id",
                             (figure,)))


def find_raw(conn: sqlite3.Connection, raw: str) -> list[sqlite3.Row]:
    """Every occurrence of a printed number (exact string) in the ledger."""
    return list(conn.execute('SELECT * FROM "values" WHERE raw = ?', (raw,)))


@dataclass(frozen=True)
class StoredValue:
    """One ledger value as tools consume it: the printed text and its exact reading."""
    id: str
    raw: str
    value: Decimal | None
    decimals: int | None
    unit: str | None
    table_id: str | None
    row_key: str | None
    col_key: str | None
    status: str

    @property
    def half_unit(self) -> Decimal | None:
        """Half a unit in the last printed place, from the parsed (exact) reading."""
        if self.value is None:
            return None
        exp = self.value.as_tuple().exponent
        return Decimal(1).scaleb(int(exp)) / 2 if isinstance(exp, int) else None


def query_values(conn: sqlite3.Connection, table_id: str | None = None,
                 row_key: str | None = None, col_key: str | None = None,
                 status: str | None = None) -> list[StoredValue]:
    """Values filtered by table, row, column and status, read back as Decimal (never float)."""
    q = 'SELECT id, raw, parsed, decimals, unit, table_id, row_key, col_key, status FROM "values"'
    where, args = [], []
    for col, v in (("table_id", table_id), ("row_key", row_key), ("col_key", col_key),
                   ("status", status)):
        if v is not None:
            where.append(f"{col} = ?")
            args.append(v)
    if where:
        q += " WHERE " + " AND ".join(where)
    out = []
    for r in conn.execute(q + " ORDER BY id", args):
        try:
            val = Decimal(r[2]) if r[2] is not None else None
        except InvalidOperation:
            val = None
        out.append(StoredValue(r[0], r[1], val, r[3], r[4], r[5], r[6], r[7], r[8]))
    return out
