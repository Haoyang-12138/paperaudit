"""Text printed a second time over the page at another scale (review copies): the copy is
dropped, ordinary repetition is kept."""
from __future__ import annotations

from typing import Any

from paperaudit.extract.pdf import _repeated_runs, _scaled_regions


def _glyphs(text: str, x: float, y: float, size: float) -> list[dict[str, Any]]:
    out, w = [], size * 0.5
    for k, ch in enumerate(text):
        out.append({"text": ch, "x0": x + k * w, "x1": x + (k + 1) * w, "top": y,
                    "size": size})
    return out


TABLE = [["1.9942", "2.4147", "0.3317"], ["2.2119", "2.5034", "0.7781"],
         ["25.78", "15.29", "3.106"], ["1.9027", "2.3081", "4.455"]]


def _page(copy: bool) -> list[dict[str, Any]]:
    chars: list[dict[str, Any]] = []
    for r, row in enumerate(TABLE):
        for c, v in enumerate(row):
            chars += _glyphs(v, 300 + 60 * c, 400 + 14 * r, 10.0)
    if copy:            # the same table again, smaller, another column and row pitch
        for r, row in enumerate(TABLE):
            for c, v in enumerate(row):
                chars += _glyphs(v, 1.05 * (300 + 60 * c) - 27, 0.75 * (400 + 14 * r) + 100,
                                 8.97)
    chars += _glyphs("LP11 modes and LP21 modes", 100, 600, 10.0)
    return chars


def test_scaled_table_copy_is_dropped() -> None:
    chars = _page(copy=True)
    drop = _scaled_regions(chars)
    dropped = [c for c in chars if (c["text"], round(c["x0"], 2), round(c["top"], 2)) in drop]
    assert dropped and all(c["size"] == 8.97 for c in dropped)
    assert len(dropped) == sum(len(v) for row in TABLE for v in row)


def test_single_table_and_subscripts_kept() -> None:
    assert _scaled_regions(_page(copy=False)) == set()
    sub = []
    for k in range(12):         # "11" subscripts at 6.5 pt everywhere next to 10 pt text
        sub += _glyphs("LP", 100 + 40 * k, 200 + 10 * k, 10.0) + \
            _glyphs("11", 110 + 40 * k, 203 + 10 * k, 6.5)
    assert _scaled_regions(sub) == set()


def test_repeated_phrase_far_away_is_kept() -> None:
    phrase = "Proceedings of the Thirty-Third Conference on Imaginary Intelligence, " * 4
    pts = [(ch, 50 + (k % 80) * 5.0, 100 + (k // 80) * 12.0)
           for k, ch in enumerate((phrase + "x" * 50 + phrase).replace(" ", ""))]
    # the second occurrence lies ~60 pt further down the page: a reference list, not a copy
    assert _repeated_runs(pts) == set()


def test_reset_body_over_the_page_is_dropped() -> None:
    import random

    rng = random.Random(1)
    body = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(320))
    first = [(ch, 50 + (k % 80) * 5.0, 100 + (k // 80) * 12.0) for k, ch in enumerate(body)]
    again = [(ch, x * 0.994 + 1.5, y * 0.99 + 2.0) for ch, x, y in first]
    drop = _repeated_runs(first + again)
    assert {(t, round(x, 2), round(y, 2)) for t, x, y in again} <= drop
    assert not drop & {(t, round(x, 2), round(y, 2)) for t, x, y in first}


def test_reflowed_second_layer_needs_another_style() -> None:
    import random

    rng = random.Random(2)
    body = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(700))
    first = [(ch, 50 + (k % 80) * 5.0, 100 + (k // 80) * 12.0) for k, ch in enumerate(body)]
    # the same text re-set with other line breaks further down the page
    again = [(ch, 50 + (k % 70) * 5.5, 300 + (k // 70) * 12.0) for k, ch in enumerate(body)]
    same = [(10.0, "Body")] * (len(first) + len(again))
    other = [(10.0, "Body")] * len(first) + [(9.96, "Other")] * len(again)
    assert _repeated_runs(first + again, same) == set()          # one style: kept
    drop = _repeated_runs(first + again, other)                  # a second layer: dropped
    assert {(t, round(x, 2), round(y, 2)) for t, x, y in again} <= drop
