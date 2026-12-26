"""Library-wide fingerprint index (FP-01): known positives and negatives with synthetic papers."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace as NS

from paperaudit.fingerprint.library import add, lookup, open_library, size


def paper(name: str, rows: list[tuple[str, ...]] = (), nums: tuple[str, ...] = (),
          doi: str | None = None) -> NS:
    return NS(doc_id=f"D-{name}", name=name, title=f"Title {name}", doi=doi,
              rows=[(r, "Table 1", f"row{i}", 2) for i, r in enumerate(rows)],
              numbers={n: [("Table 2", 3)] for n in nums}, images=[])


ROW = ("31.427", "0.9183", "2.0571")
RARE = ("1.378731", "999.99905", "0.0462817", "12.48391")


def test_row_and_rare_numbers_found_in_library(tmp_path: Path) -> None:
    conn = open_library(tmp_path / "lib.sqlite")
    add(conn, paper("old", rows=[ROW], nums=RARE))
    assert size(conn) == 1
    got = lookup(conn, paper("new", rows=[ROW], nums=RARE + ("7.70219",)))
    kinds = sorted(f.detector for f in got)
    assert kinds == ["fingerprint.library_numbers.v1", "fingerprint.library_rows.v1"]
    assert all(f.extra["library_paper"]["name"] == "old" for f in got)
    # row values are not counted again as shared numbers
    nums = next(f for f in got if "numbers" in f.detector)
    assert nums.extra["shared"] == sorted(RARE)


def test_negatives(tmp_path: Path) -> None:
    conn = open_library(tmp_path / "lib.sqlite")
    add(conn, paper("old", rows=[ROW], nums=RARE[:2], doi="10.1/abc"))
    assert lookup(conn, paper("other", rows=[("1.1", "2.2", "3.3")], nums=RARE[:2])) == []
    assert lookup(conn, paper("old2", rows=[ROW], doi="10.1/ABC")) == []      # same DOI
    assert lookup(conn, paper("new", rows=[ROW]), exclude={"D-old"}) == []    # in the set
    for n in ("b1", "b2"):                                   # shared baseline: in ≥3 papers
        add(conn, paper(n, rows=[ROW]))
    assert lookup(conn, paper("new", rows=[ROW])) == []


def test_re_adding_replaces(tmp_path: Path) -> None:
    conn = open_library(tmp_path / "lib.sqlite")
    add(conn, paper("old", rows=[ROW]))
    add(conn, paper("old", rows=[("5.5555", "6.6666")]))
    assert size(conn) == 1 and lookup(conn, paper("new", rows=[ROW])) == []


def test_identical_image_pixels(tmp_path: Path) -> None:
    conn = open_library(tmp_path / "lib.sqlite")
    old = paper("old")
    old.images = [("D-old:img3", 4, "ab" * 32, None)]
    add(conn, old)
    new = paper("new")
    new.images = [("D-new:img1", 2, "ab" * 32, None), ("D-new:img2", 3, "cd" * 32, None)]
    (f,) = lookup(conn, new)
    assert f.detector == "fingerprint.library_images.v1" and "img3" in f.observed
    for n in ("b1", "b2"):                              # same pixels in ≥3 papers: furniture
        q = paper(n)
        q.images = [("x:img", 1, "ab" * 32, None)]
        add(conn, q)
    assert lookup(conn, new) == []
