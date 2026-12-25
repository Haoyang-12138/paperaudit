"""Table reconstruction from word boxes (task EXT-03).

Input: a table region (from :mod:`captions`) and the page's words. Output: rows, columns,
multi-level header labels and cells that keep the raw string, the parsed value, the displayed
precision and the cell's bounding box.

Method:

1. Rows: words inside the region grouped by vertical position.
2. Data rows: rows where most cells after the first are numbers. Column boundaries come from the
   horizontal projection of data-row words only — header cells are often centred across several
   columns and would bridge the gaps.
3. Header rows: rows above the first data row. A header cell spanning several columns contributes
   its text to each of them, giving keys such as ``"Dataset 1 / PSNR"``.
4. Rows after the last data row that are not tabular are kept as footnotes.

Quality gates (never guess):

* a cell containing more than one number → ``extraction_uncertain`` (a column gap was too narrow
  or two values were typeset together);
* a word straddling a column boundary → ``extraction_uncertain``;
* rows whose occupied-column pattern differs from the majority are listed in ``notes``.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise
from typing import Any

from .captions import Located
from .layout import DocumentLayout, Line, group_lines
from .numparse import find_numbers, parse_number
from .pdf import BBox, Graphic, PdfDocument, Word

_EMPTY = {"", "-", "—", "–", "/", "n/a", "N/A", "NA", "–/–", "×", "x"}
_NUMERIC_TOKEN = re.compile(r"\d")


@dataclass
class Cell:
    row: int
    col: int
    raw: str
    bbox: BBox | None
    value: Decimal | None = None
    decimals: int | None = None
    unit: str | None = None
    status: str = "ok"           # ok | empty | text | extraction_uncertain
    notes: list[str] = field(default_factory=list)


@dataclass
class TableRow:
    index: int
    key: str
    cells: list[Cell]
    page: int


@dataclass
class Table:
    id: str
    pages: list[int]
    caption: str
    columns: list[str]                   # column keys (joined header labels)
    header_rows: list[list[str]]         # header text per row, per column
    rows: list[TableRow]
    footnotes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    status: str = "ok"                   # ok | not_tabular | no_region

    def cell(self, row_key: str, col_key: str) -> Cell:
        c = self.columns.index(col_key)
        for r in self.rows:
            if r.key == row_key:
                return r.cells[c]
        raise KeyError(row_key)

    @property
    def n_cols(self) -> int:
        return len(self.columns)


_SPACED_POINT = re.compile(r"^([-\u2212]?\d+)\s+\.\s+(\d+)$")
_SPLIT_SIGN = re.compile(r"^([-\u2212\u2013+])\s+(?=[\d.])")


SCRIPT_RATIO = 0.85


def _split_scripts(words: list[Word]) -> tuple[list[Word], list[Word]]:
    """Separate base-size words from sub/superscripts (smaller font) inside one cell."""
    sizes = [w.size for w in words if w.size]
    if not sizes:
        return words, []
    big = max(sizes)
    main = [w for w in words if not w.size or w.size > SCRIPT_RATIO * big]
    return main, [w for w in words if w not in main]


def _glue(run: list[Word], text: str) -> Word:
    return Word(text=text, page=run[0].page,
                bbox=(min(w.bbox[0] for w in run), min(w.bbox[1] for w in run),
                      max(w.bbox[2] for w in run), max(w.bbox[3] for w in run)),
                font=run[0].font, size=max((w.size or 0) for w in run) or None,
                upright=run[0].upright)


SIGNS = {"(cid:0)", "−", "-", "–", "+", "±"}


def _runs(words: list[Word]) -> list[list[Word]]:
    """Glyphs that touch (gap < 0.6 pt) and overlap vertically, whatever their font: TeX
    tables set one number from several fonts ("166", "." in maths italic, "0")."""
    out: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.bbox[0], w.bbox[1])):
        for run in out:
            last = run[-1]
            ov = min(last.bbox[3], w.bbox[3]) - max(last.bbox[1], w.bbox[1])
            same = abs((last.size or 0) - (w.size or 0)) < 0.3
            # a sign glyph is set with extra space before the digits ("−  4.4")
            room = 0.65 * (last.size or 0) if last.text in SIGNS else 0.6
            if same and -0.6 <= w.bbox[0] - last.bbox[2] <= room and \
                    ov > 0.5 * min(last.bbox[3] - last.bbox[1], w.bbox[3] - w.bbox[1]):
                run.append(w)
                break
        else:
            out.append([w])
    return out


def _stack_scripts(words: list[Word]) -> list[Word]:
    """Asymmetric uncertainties set as a stacked superscript and subscript (166.0⁺⁶·⁴₋₄.₄)
    straddle the base line, so line grouping put each script on a row of its own. Join each
    number's glyphs, then move a smaller run that starts at the base number's right edge onto
    the base number's line; the cell keeps the base value and records the scripts."""
    sizes = [w.size for w in words if w.size]
    if not sizes:
        return words
    big = max(sizes)
    small = [w for w in words if w.size and w.size <= SCRIPT_RATIO * big]
    if not small:
        return words
    main = [w for w in words if w not in small]
    base_runs = [_glue(r, "".join(w.text for w in r)) for r in _runs(main)]
    out = list(base_runs)
    for r in _runs(small):
        text = "".join(w.text for w in r).replace("(cid:0)", "−")
        sw = _glue(r, text)
        cy = (sw.bbox[1] + sw.bbox[3]) / 2
        hosts = [b for b in base_runs if -1.0 <= sw.bbox[0] - b.bbox[2] <= 2.0
                 and b.bbox[1] - 0.8 * big <= cy <= b.bbox[3] + 0.8 * big]
        # stacked rows sit close together: the nearest base number owns the script
        host = min(hosts, key=lambda b: abs(cy - (b.bbox[1] + b.bbox[3]) / 2), default=None)
        if host is not None and re.match(r"^[+−\-–]?\d", text):
            mid = (host.bbox[1] + host.bbox[3]) / 2
            h = (sw.bbox[3] - sw.bbox[1]) / 2
            sw = Word(text=text, page=sw.page,
                      bbox=(sw.bbox[0], mid - h, sw.bbox[2], mid + h),
                      font=sw.font, size=sw.size, upright=sw.upright)
        out.append(sw)
    return out


def _join_sign(raw: str) -> str:
    """'- 0.30' → '-0.30': a sign glyph extracted as its own word (common with math fonts).
    '0 . 15' → '0.15': a letter-spaced font split around the decimal point."""
    return _SPACED_POINT.sub(r"\1.\2", _SPLIT_SIGN.sub(r"\1", raw.strip()))


def _is_number_token(text: str) -> bool:
    """A number, including a decimal-comma one (``3,14``): whether a table reads commas as
    decimal points is decided for the whole table later (``_apply_decimal_comma``)."""
    from .numparse import DECIMAL_COMMA

    if DECIMAL_COMMA.match(text.strip()):
        return True
    return bool(_NUMERIC_TOKEN.search(text)) and parse_number(text).status == "ok"


def _is_data_row(line: Line, gap: float) -> bool:
    """Most cells after the first are numbers. Cells are phrases, so a header such as
    'Dataset 1' does not count as numeric because it contains a digit."""
    cells = _phrases(line, gap)
    if len(cells) < 2:
        return False
    rest = [_join_sign(" ".join(w.text for w in _split_scripts(c)[0])) for c in cells[1:]]
    return sum(_is_number_token(t) for t in rest) >= 0.5 * len(rest)


def _column_intervals(rows: list[Line], min_gap: float) -> list[tuple[float, float]]:
    spans = sorted((w.bbox[0], w.bbox[2]) for row in rows for w in row.words)
    merged: list[list[float]] = []
    for x0, x1 in spans:
        if merged and x0 - merged[-1][1] < min_gap:
            merged[-1][1] = max(merged[-1][1], x1)
        else:
            merged.append([x0, x1])
    return [(a, b) for a, b in merged]


def _assign(word: Word, cols: list[tuple[float, float]]) -> tuple[list[int], bool]:
    """Columns a word belongs to, and whether it straddles a boundary inside the data area."""
    hit = [i for i, (a, b) in enumerate(cols) if word.bbox[0] < b and word.bbox[2] > a]
    if hit:
        return hit, len(hit) > 1
    cx = (word.bbox[0] + word.bbox[2]) / 2
    nearest = min(range(len(cols)), key=lambda i: min(abs(cx - cols[i][0]), abs(cx - cols[i][1])))
    return [nearest], False


def _phrases(line: Line, gap: float) -> list[list[Word]]:
    out: list[list[Word]] = []
    for w in line.words:
        if out and w.bbox[0] - out[-1][-1].bbox[2] < gap:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _header_texts(line: Line, cols: list[tuple[float, float]], gap: float) -> list[str]:
    """Header text per column. A phrase centred over several columns (a spanning header) is given
    to every column whose centre lies closer to it than to any other phrase and within its reach.
    """
    phrases = _phrases(line, gap)
    extents = [(p[0].bbox[0], p[-1].bbox[2]) for p in phrases]
    centres = [(a + b) / 2 for a, b in extents]
    texts = [""] * len(cols)
    for i, (a, b) in enumerate(cols):
        c = (a + b) / 2
        j = min(range(len(phrases)), key=lambda k: abs(c - centres[k]))
        lo, hi = extents[j]
        distance = 0.0 if lo <= c <= hi else min(abs(c - lo), abs(c - hi))
        if distance <= 0.75 * (hi - lo) + gap:
            texts[i] = " ".join(w.text for w in phrases[j])
    return texts


def _has_value(line: Line, gap: float) -> bool:
    return any(_is_number_token(_join_sign(" ".join(w.text for w in ph)))
               for ph in _phrases(line, gap)[1:])


def _regroup_spans(lines: list[Line], header_rows: list[list[str]],
                   cols: list[tuple[float, float]], gap: float) -> None:
    """Assign spanning header phrases by repetition of the row below/above them.

    "UPS 3D-HEVC Ours UPS 3D-HEVC Ours" under (or over) "BD-rate (%)  BD-PSNR (dB)" means two
    groups of three columns. Spanning labels are often left-aligned, so centre distance alone
    can hand the third column of the first group to the second label; repetition is the
    stronger cue. Only applied when the k spanning phrases fall one into each chunk.
    """
    for i, line in enumerate(lines):
        all_phrases = _phrases(line, gap)
        for j, other in enumerate(header_rows):
            if j == i:
                continue
            filled = [c for c, t in enumerate(other) if t]
            if not filled or filled != list(range(filled[0], filled[-1] + 1)):
                continue
            lo, hi = cols[filled[0]][0] - gap, cols[filled[-1]][1] + gap
            # only phrases over the repeated block; a row label ("Sequence") stays where it is
            phrases = [ph for ph in all_phrases
                       if lo <= (ph[0].bbox[0] + ph[-1].bbox[2]) / 2 <= hi]
            k = len(phrases)
            seq = [other[c].lower() for c in filled]
            if k < 2 or len(seq) % k or len(seq) // k < 2:
                continue
            p = len(seq) // k
            if any(seq[t * p:(t + 1) * p] != seq[:p] for t in range(k)):
                continue
            chunks = [filled[t * p:(t + 1) * p] for t in range(k)]
            if not all(cols[chunk[0]][0] - gap <= (ph[0].bbox[0] + ph[-1].bbox[2]) / 2
                       <= cols[chunk[-1]][1] + gap
                       for ph, chunk in zip(phrases, chunks, strict=True)):
                continue
            for c in filled:
                header_rows[i][c] = ""
            for ph, chunk in zip(phrases, chunks, strict=True):
                text = " ".join(w.text for w in ph)
                for c in chunk:
                    header_rows[i][c] = text
            break


def _union(boxes: list[BBox]) -> BBox | None:
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _make_cell(row: int, col: int, words: list[Word], uncertain: bool) -> Cell:
    raw = " ".join(w.text for w in words)
    cell = Cell(row=row, col=col, raw=raw, bbox=_union([w.bbox for w in words]))
    if raw.strip() in _EMPTY:
        cell.status = "empty"
        return cell
    main, scripts = _split_scripts(words)
    if scripts and main:
        main_raw = _join_sign(" ".join(w.text for w in main))
        if parse_number(main_raw).status == "ok" and all(
                find_numbers(w.text) for w in scripts):
            cell.notes.append("sub/superscript values (asymmetric uncertainty?) ignored: "
                              + " ".join(w.text for w in scripts))
            raw = main_raw
    signed = _SPLIT_SIGN.sub(r"\1", raw.strip())
    if signed != raw.strip():
        cell.notes.append("sign glyph separated from digits; joined")
    joined = _join_sign(raw)
    if _SPACED_POINT.sub(r"\1.\2", signed) != signed:
        cell.notes.append("spaces around decimal point removed (letter-spaced font)")
    raw = joined
    nums = find_numbers(raw)
    if len(nums) > 1 and parse_number(raw).status != "ok":
        cell.status = "extraction_uncertain"
        cell.notes.append(f"{len(nums)} numbers in one cell")
        return cell
    pn = parse_number(raw)
    if pn.status == "ok":
        cell.value, cell.decimals, cell.unit = pn.value, pn.decimals, pn.unit
    else:
        cell.status = "text"
    if uncertain:
        cell.status = "extraction_uncertain"
        cell.notes.append("word straddles a column boundary")
    return cell


def _apply_decimal_comma(table: Any) -> None:
    """A table that writes decimals with commas (3,14) is re-read with the comma as the
    decimal point; ``1,234``-style thousands separators are left alone (see
    ``numparse.uses_decimal_comma``)."""
    from .numparse import DECIMAL_COMMA, uses_decimal_comma

    raws = [c.raw for r in table.rows for c in r.cells[1:] if c.raw]
    if not uses_decimal_comma(raws):
        return
    for r in table.rows:
        for c in r.cells[1:]:
            if not (c.raw and DECIMAL_COMMA.match(c.raw.strip())):
                continue
            # "3,14" was read as two numbers (3 and 14): that split is exactly the comma being
            # a decimal point, so it is the only uncertainty this re-reading resolves
            split_only = (c.status == "extraction_uncertain"
                          and c.notes == ["2 numbers in one cell"])
            if c.status in ("ok", "text") or split_only:
                pn = parse_number(c.raw, decimal_comma=True)
                if pn.status == "ok":
                    if split_only:
                        c.notes = []
                    c.value, c.decimals, c.status = pn.value, pn.decimals, "ok"
                    c.notes.append("decimal comma (table uses commas for decimals)")
    table.notes.append("decimal commas: values read with ',' as the decimal point")


def _rule_header_end(rows: list[Line], rules: list[float]) -> int | None:
    """Index of the first body row, taken from the first horizontal rule that separates rows.

    Typeset tables put a rule under the header. If such a rule lies between two rows (not above
    the first row), every row below it is body, whatever its content.
    """
    if len(rows) < 2:
        return None
    first_top = rows[0].bbox[1]
    for y in sorted(rules):
        if y <= first_top:
            continue
        below = [i for i, r in enumerate(rows) if r.bbox[1] >= y - 1]
        if below and below[0] > 0:
            return below[0]
        break
    return None


_DEC_HEAD = re.compile(r"^[-+−]?\d+\.(\d{3}\s?)+$")     # 1.378 (a group may follow)
_GROUP = re.compile(r"^\d{3}$")


def join_digit_groups(words: list[Word]) -> list[Word]:
    """Thin-space digit grouping ('1.378 731', '999.999 049'; SI/IOP style) is one number.
    A three-digit word right after a number whose decimals come in groups of three, with a gap
    far smaller than a column gap (< 0.4 of the font size), is joined to it; without that, the
    two parts were read as two numbers, sometimes in two columns."""
    from dataclasses import replace

    out: list[Word] = []
    for w in sorted(words, key=lambda w: (w.page, round(w.bbox[1]), w.bbox[0])):
        if out:
            prev = out[-1]
            size = prev.size or w.size or 10.0
            same_line = prev.page == w.page and abs(prev.bbox[1] - w.bbox[1]) < 0.4 * size
            gap = w.bbox[0] - prev.bbox[2]
            if same_line and 0 <= gap < 0.4 * size and _DEC_HEAD.match(prev.text) and \
                    _GROUP.match(w.text):
                out[-1] = replace(prev, text=prev.text + w.text,
                                  bbox=(prev.bbox[0], min(prev.bbox[1], w.bbox[1]),
                                        w.bbox[2], max(prev.bbox[3], w.bbox[3])))
                continue
        out.append(w)
    return out


def build_table(words: list[Word], table_id: str, caption: str, page: int,
                min_gap: float | None = None, rules: list[float] | None = None) -> Table:
    words = join_digit_groups(_stack_scripts(words))
    rows = group_lines(words)
    sizes = [w.size for w in words if w.size]
    size = sorted(sizes)[len(sizes) // 2] if sizes else 10.0
    gap = min_gap if min_gap is not None else 0.6 * size
    data_idx = [i for i, r in enumerate(rows) if _is_data_row(r, gap)]
    body_start = _rule_header_end(rows, rules or [])
    if body_start is not None:
        # A text-only row right under the rule whose phrases are not in the label column is a
        # second header row (e.g. "BD-rate (%)   BD-PSNR (dB)" under the method names).
        left = min(w.bbox[0] for w in words)
        while (body_start < len(rows) - 1 and not _has_value(rows[body_start], gap)
               and all(ph[0].bbox[0] > left + 2 * gap for ph in _phrases(rows[body_start], gap))):
            body_start += 1
        # A rule marks the end of the header; the body runs to the last rule below it (rows
        # under that rule are footnotes) or to the last data row.
        below = [y for y in (rules or []) if y > rows[body_start].bbox[1]]
        if below:
            end = max(i for i, r in enumerate(rows) if r.bbox[1] < max(below))
        else:
            end = data_idx[-1] if data_idx else len(rows) - 1
        candidate = list(range(body_start, end + 1))
        has_number = any(_is_number_token(_join_sign(" ".join(w.text for w in ph)))
                         for i in candidate for ph in _phrases(rows[i], gap)[1:])
        if candidate and has_number:
            data_idx = candidate
    if not data_idx:
        return Table(id=table_id, pages=[page], caption=caption, columns=[], header_rows=[],
                     rows=[], status="not_tabular",
                     notes=["no row where most cells are numbers"])

    # Text-only rows at the top of the body with nothing in the label column are sub-headers
    # ("GFLOPs (G)  Acc. (%)  GFLOPs (G)  Acc. (%)" under dataset names).
    left = min(w.bbox[0] for w in words)

    def subheader(i: int) -> bool:
        phrases = _phrases(rows[i], gap)
        return (not _has_value(rows[i], gap) and len(phrases) >= 2
                and all(ph[0].bbox[0] > left + 2 * gap for ph in phrases)) or (
            # a label spanning two header lines ("Method") followed by a sub-header row
            not _has_value(rows[i], gap) and len(phrases) == 1 and i + 1 < len(rows)
            and not _has_value(rows[i + 1], gap) and len(_phrases(rows[i + 1], gap)) >= 2)

    while len(data_idx) > 1 and subheader(data_idx[0]):
        data_idx = data_idx[1:]
    first, last = data_idx[0], data_idx[-1]
    body = rows[first:last + 1]
    # columns come from rows that hold values; text-only rows (group labels, spanning
    # sub-headers inside the body) would bridge neighbouring columns
    defining = [rows[i] for i in data_idx if _is_data_row(rows[i], gap)] or \
        [rows[i] for i in data_idx]
    cols = _column_intervals(defining, gap)
    n = len(cols)

    # header: rows above the first data row
    header_rows = [_header_texts(r, cols, gap) for r in rows[:first]]
    _regroup_spans(rows[:first], header_rows, cols, gap)
    columns = []
    for i in range(n):
        parts: list[str] = []
        for hr in header_rows:
            if hr[i] and (not parts or parts[-1] != hr[i]):
                parts.append(hr[i])
        columns.append(" / ".join(parts) if parts else f"col{i}")
    if len(set(columns)) != len(columns):
        seen: Counter[str] = Counter()
        for i, c in enumerate(columns):
            seen[c] += 1
            if seen[c] > 1:
                columns[i] = f"{c} [{seen[c]}]"

    table = Table(id=table_id, pages=[page], caption=caption, columns=columns,
                  header_rows=header_rows, rows=[])
    patterns: Counter[tuple[int, ...]] = Counter()
    last_key = ""
    for idx, r in enumerate(body):
        buckets: list[list[Word]] = [[] for _ in range(n)]
        straddle = [False] * n
        for w in r.words:
            hit, crosses = _assign(w, cols)
            buckets[hit[0]].append(w)
            if crosses:
                straddle[hit[0]] = True
        cells = [_make_cell(idx, c, buckets[c], straddle[c]) for c in range(n)]
        key = cells[0].raw if cells[0].raw else ""
        if not key:
            key = f"{last_key} (cont.)" if last_key and not _is_data_row(r, gap) else f"row{idx}"
        last_key = key if not key.endswith("(cont.)") else last_key
        table.rows.append(TableRow(index=idx, key=key, cells=cells, page=page))
        patterns[tuple(i for i, b in enumerate(buckets) if b)] += 1

    _merge_vertical_text(table)
    _fill_group_labels(table)
    _apply_decimal_comma(table)
    _split_exponents(table)
    _lift_offset_column(table)

    # Safety gate: a header with more cells than detected columns means columns were merged.
    # Values may sit under the wrong header, so none of them may be used with confidence.
    header_cells = max((sum(1 for ph in _phrases(r, gap)
                            if any(ch.isalnum() for w in ph for ch in w.text))
                        for r in rows[:first]), default=0)
    reasons = []
    if header_cells > n:
        reasons.append(f"header has {header_cells} cells but {n} columns were detected")
    # Safety gate: many fragment rows (few filled cells while most rows are full) mean values
    # are printed offset from their rows, so row assignment cannot be trusted.
    filled = [sum(1 for cell in row.cells if cell.raw) for row in table.rows]
    if filled:
        typical = sorted(filled)[len(filled) // 2]
        fragments = sum(1 for k in filled if k < 0.5 * typical)
        if typical >= 3 and fragments > 0.2 * len(filled):
            reasons.append(f"{fragments} of {len(filled)} rows are fragments")
    if reasons:
        table.notes.append("; ".join(reasons) + "; structure unreliable, all values marked uncertain")
        for row in table.rows:
            for cell in row.cells:
                if cell.status in ("ok", "text"):
                    cell.status = "extraction_uncertain"
                    cell.notes.append("table structure unreliable")

    common = patterns.most_common(1)[0][0] if patterns else ()
    odd = [row.key for row in table.rows
           if tuple(i for i, c in enumerate(row.cells) if c.raw) != common]
    if odd:
        table.notes.append(f"rows with a different occupied-column pattern: {odd}")
    table.footnotes = [r.text for r in rows[last + 1:]]
    keys = [row.key for row in table.rows]
    if len(set(keys)) != len(keys):
        table.notes.append("duplicate row keys; use row indices to address cells")
    return table


SPLIT_TEN = re.compile(r"^(?:[×x·]\s*)?10$")
EXP_PIECE = re.compile(r"(?:^|\s)(?:[×x·]|\(cid:\d+\)|[−-]?\d{1,2}$)")


def _split_exponents(table: Table) -> None:
    """A number in scientific notation whose "× 10" and exponent fell into the next cell or
    the next line ("2.627" | "10", then "×" | "(cid:0) 4" below) reads as 2.627 instead of
    2.627 × 10⁻⁴. The mantissa cannot be trusted: mark it extraction_uncertain."""
    rows = table.rows
    for i, r in enumerate(rows):
        near = [rows[k] for k in (i - 1, i + 1) if 0 <= k < len(rows)]
        for j, c in enumerate(r.cells):
            if c.status != "ok" or c.value is None:
                continue
            nxt = r.cells[j + 1].raw.strip() if j + 1 < len(r.cells) else ""
            glued = re.search(r"\s(?:[×x·]\s*)?10$", c.raw.strip()) is not None
            ten_next = SPLIT_TEN.match(nxt) is not None
            exp_near = any(
                k < len(q.cells) and (q.cells[k].raw.strip().startswith(("×", "x ", "·"))
                                      or "(cid:" in q.cells[k].raw)
                for q in near for k in (j, j + 1))
            if glued or (ten_next and exp_near):
                c.status = "extraction_uncertain"
                c.notes.append("scientific notation split across cells or lines; the "
                               "mantissa alone is not the value")


def _lift_offset_column(table: Table) -> None:
    """A column printed half a row low (values set between two rows): each data row has that
    cell empty and is followed by a continuation row holding only that cell. When this
    happens on at least two rows, the values move up into their rows (assigned in order)."""
    rows = table.rows
    lifts: dict[int, list[int]] = {}
    for i in range(len(rows) - 1):
        r, nxt = rows[i], rows[i + 1]
        if r.key.endswith("(cont.)") or not nxt.key.endswith("(cont.)"):
            continue
        filled = [j for j, c in enumerate(nxt.cells) if j and c.raw]
        if len(filled) != 1:
            continue
        j = filled[0]
        if j < len(r.cells) and not r.cells[j].raw and nxt.cells[j].value is not None:
            lifts.setdefault(j, []).append(i)
    for j, idx in lifts.items():
        if len(idx) < 2:
            continue
        for i in idx:
            src, dst = rows[i + 1].cells[j], rows[i].cells[j]
            src.row = dst.row
            src.notes.append("column printed half a row low; assigned to the row above")
            rows[i].cells[j] = src
            rows[i + 1].cells[j] = Cell(row=rows[i + 1].index, col=j, raw="", bbox=None,
                                        status="empty")
    gone = {id(r) for r in rows if r.key.endswith("(cont.)")
            and not any(c.raw for c in r.cells[1:]) and not r.cells[0].raw}
    if gone:
        table.rows = [r for r in rows if id(r) not in gone]
        for k, r in enumerate(table.rows):
            r.index = k
            for c in r.cells:
                c.row = k


def _merge_vertical_text(table: Table) -> None:
    """A row holding only text cells that are empty in both neighbouring rows is a cell merged
    vertically across those rows ("300/300" centred between two rows). Copy it into both and drop
    the row. Numeric fragments are left alone: they are usually values printed offset from their
    row, and guessing their row would create confident errors (the fragment gate handles them).
    """
    i = 1
    while i < len(table.rows) - 1:
        row, prev, nxt = table.rows[i], table.rows[i - 1], table.rows[i + 1]
        filled = [c for c in row.cells if c.raw]
        if filled and all(c.value is None for c in filled) and len(filled) < table.n_cols / 2 \
                and all(not prev.cells[c.col].raw and not nxt.cells[c.col].raw for c in filled):
            for c in filled:
                for target in (prev, nxt):
                    cell = target.cells[c.col]
                    cell.raw, cell.status, cell.bbox = c.raw, c.status, c.bbox
                    cell.notes.append("vertically merged cell shared with the neighbouring row")
            del table.rows[i]
            continue
        i += 1
    for k, row in enumerate(table.rows):
        row.index = k
        for c in row.cells:
            c.row = k


def _fill_group_labels(table: Table) -> None:
    """Label columns (left of the first numeric column) printed once per group of rows are
    filled downwards. Value columns are never filled: an empty value cell may mean missing data.
    """
    n = len(table.rows)
    value_cols = [c for c in range(table.n_cols)
                  if sum(r.cells[c].value is not None for r in table.rows) >= 0.8 * n]
    if not value_cols:
        return
    label_cols = range(min(value_cols))
    for prev, row in pairwise(table.rows):
        if not any(c.value is not None for c in row.cells):
            continue
        for c in label_cols:
            cell, above = row.cells[c], prev.cells[c]
            if cell.raw or not above.raw:
                break
            cell.raw, cell.value, cell.decimals = above.raw, above.value, above.decimals
            cell.status = above.status
            cell.notes.append("group label filled down from the row above")
        if row.cells[0].raw and row.key.startswith("row"):
            row.key = row.cells[0].raw


def _words_in(region: BBox, words: list[Word], exclude: BBox | None) -> list[Word]:
    x0, top, x1, bottom = region
    out = []
    for w in words:
        # vertically, the word's middle decides: a last row whose tall glyphs (degree signs,
        # brackets) poke below the closing rule used to be cut off
        mid = (w.bbox[1] + w.bbox[3]) / 2
        if not (x0 - 1 <= w.bbox[0] and w.bbox[2] <= x1 + 1 and top - 1 <= mid <= bottom + 1):
            continue
        if exclude and exclude[1] - 1 <= w.bbox[1] and w.bbox[3] <= exclude[3] + 1:
            continue
        out.append(w)
    return out


def _rules_in(region: BBox, graphics: list[Graphic], min_cover: float = 0.85) -> list[float]:
    """Heights of horizontal rules that span (almost) the whole table.

    Rules are drawn as lines, thin rectangles or flat curves, sometimes in segments; segments at
    the same height are merged. Partial rules (``\\cmidrule`` under a spanning header) do not
    separate header from body and are left out.
    """
    x0, top, x1, bottom = region
    width = x1 - x0
    found: list[tuple[float, list[tuple[float, float]]]] = []
    for g in graphics:
        gx0, gt, gx1, gb = g.bbox
        if g.kind == "image" or gb - gt >= 2.0 or not top - 3 <= gt <= bottom + 3:
            continue
        y = (gt + gb) / 2
        for fy, segs in found:
            if abs(y - fy) < 1.5:
                segs.append((gx0, gx1))
                break
        else:
            found.append((y, [(gx0, gx1)]))
    out = []
    for y, segs in found:
        covered, end = 0.0, x0
        for a, b in sorted(segs):
            a, b = max(a, end), min(b, x1)
            if b > a:
                covered += b - a
                end = b
        if covered >= min_cover * width:
            out.append(y)
    return sorted(out)


def extract_tables(layout: DocumentLayout, located: list[Located],
                   doc: PdfDocument | None = None) -> list[Table]:
    """Build every located table; continued parts are appended to the preceding table.

    Pass ``doc`` to use horizontal rules for header detection.
    """
    tables: list[Table] = []
    by_label: dict[str, Table] = {}
    for loc in located:
        if loc.kind != "table":
            continue
        tid = loc.id
        if loc.region is None:
            tables.append(Table(id=tid, pages=[loc.page], caption=loc.caption, columns=[],
                                header_rows=[], rows=[], status="no_region",
                                notes=loc.notes))
            continue
        page = layout.page(loc.page)
        words = [w for ln in page.lines for w in ln.words]
        rules = _rules_in(loc.region, doc.graphics(loc.page)) if doc is not None else None
        part = build_table(_words_in(loc.region, words, loc.caption_bbox), tid, loc.caption,
                           loc.page, rules=rules)
        prev = by_label.get(tid)
        if loc.continued and prev is not None and prev.status == "ok" and part.status == "ok":
            _append_continuation(prev, part)
            continue
        if loc.continued and prev is None:
            part.notes.append("continuation without a preceding part")
        if any(t.id == tid for t in tables):
            # the same label located twice and not merged as a continuation: keep both, under
            # distinct ids, so their values cannot collide (one duplicate used to abort the
            # whole run with a ledger key error)
            k = 2 + sum(1 for t in tables if t.id.startswith(f"{tid} [part"))
            part.id = f"{tid} [part {k}]"
            part.notes.append(f"a second table labelled {tid!r}; kept separately")
        tables.append(part)
        by_label.setdefault(tid, part)
    _document_decimal_comma(tables)
    return tables


def _document_decimal_comma(tables: list[Table]) -> None:
    """A document whose other tables write decimals with commas makes "1,234" ambiguous in a
    table that only has three-digit comma groups (1.234 or 1234?): those cells are marked
    extraction_uncertain instead of being read as thousands."""
    from .numparse import DECIMAL_COMMA

    if not any(any("decimal commas" in n for n in t.notes) for t in tables):
        return
    for t in tables:
        if any("decimal commas" in n for n in t.notes):
            continue
        for r in t.rows:
            for c in r.cells[1:]:
                if c.status == "ok" and c.raw and DECIMAL_COMMA.match(c.raw.strip()):
                    c.status = "extraction_uncertain"
                    c.notes.append("other tables of this document use decimal commas: "
                                   "'1,234' may mean 1.234")


def _append_continuation(prev: Table, part: Table) -> None:
    prev.pages.append(part.pages[0])
    if part.n_cols != prev.n_cols:
        prev.notes.append(f"continuation on page {part.pages[0]} has {part.n_cols} columns, "
                          f"expected {prev.n_cols}; rows kept with their own layout")
    offset = len(prev.rows)
    for r in part.rows:
        r.index += offset
        for c in r.cells:
            c.row += offset
        prev.rows.append(r)
    prev.footnotes += part.footnotes
    prev.notes += [f"page {part.pages[0]}: {n}" for n in part.notes]
