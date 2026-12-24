"""Robust number parsing for text extracted from PDFs (design.md §4 M2).

Pitfalls covered (each observed in manual audits):

* Unicode minus signs (U+2212 and friends) — a missed minus flips a value's sign.
* Spaced scientific notation, e.g. ``4.2817E + 03``.
* ``×10^n`` forms, including superscript digits ``×10⁻⁵`` and ``× 10−5``.
* Units attached without a space, e.g. ``18.42ms``.
* Thousands separators ``1,234.5``.
* En dash used for ranges: ``25–45`` is two positive numbers, not 25 and −45.
* Numbers glued to words (``SDK12.4``, ``Fig.10``) are not treated as data values.
* ``±`` uncertainties and leading qualifiers (``~``, ``≈``, ``<``, ``≤``...).

Values are kept as :class:`decimal.Decimal` together with the raw string and the
displayed precision, so that later checks can reason with rounding intervals rather
than exact equality. Parsing failures are reported, never silently turned into 0.

Not handled here (needs layout or rendering, see M2): exponents that were flattened by
text extraction (``10³`` extracted as ``103``), and numbers split across lines.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

MINUS_CHARS = "-−‒–—﹣－"
SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")

_SIGN = rf"[{MINUS_CHARS}+]"
_MANTISSA = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
_EXP_E = rf"\s?[eE]\s?(?P<e_sign>[{MINUS_CHARS}+])?\s?(?P<e_digits>\d+)"
_EXP_X10 = (
    rf"\s?[×xX*·]\s?10\s?(?:\^|\*\*)?\s?"
    rf"(?:(?P<x_sign>[{MINUS_CHARS}+])?\s?(?P<x_digits>\d+)|(?P<x_sup>[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))"
)
_POW10 = (r"10(?:(?P<p_sup>[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
          rf"|(?:\^|\*\*)\s?(?P<p_sign>[{MINUS_CHARS}+])?(?P<p_digits>\d+))")
_UNIT = r"(?P<unit>%|‰|[A-Za-zµμ°Ω][A-Za-zµμ°Ω/²³⁻¹·]*)"

NUMBER_RE = re.compile(
    rf"(?P<sign>{_SIGN})?"
    rf"(?:(?P<pow10>{_POW10})|(?P<mantissa>{_MANTISSA})(?:{_EXP_E}|{_EXP_X10})?)"
    rf"(?:{_UNIT})?"
)

_QUALIFIERS = {"~": "approx", "≈": "approx", "∼": "approx", "<": "lt", ">": "gt",
               "≤": "le", "≥": "ge", "⩽": "le", "⩾": "ge"}


@dataclass
class ParsedNumber:
    raw: str
    value: Decimal | None
    status: str = "ok"                      # "ok" | "failed"
    start: int | None = None                # offsets in the source text (find_numbers)
    end: int | None = None
    mantissa: str | None = None
    exponent: int = 0
    decimals: int | None = None             # digits after the point in the mantissa
    sig_figs: int | None = None
    unit: str | None = None
    qualifier: str | None = None
    uncertainty: Decimal | None = None
    notes: list[str] = field(default_factory=list)

    def interval(self) -> tuple[Decimal, Decimal] | None:
        """Interval of true values consistent with the displayed precision.

        ``1.4`` → [1.35, 1.45]; ``4.2817E+03`` → [4281.65, 4281.75].
        """
        if self.value is None or self.decimals is None:
            return None
        half = Decimal(5) * Decimal(10) ** (self.exponent - self.decimals - 1)
        return (self.value - half, self.value + half)


def _sign_is_minus(text: str, sign_pos: int) -> bool:
    """A dash counts as a minus sign only if it is not glued to a preceding token.

    ``25–45`` → the dash is a range separator; ``(−0.5`` or ``= −0.5`` → minus.
    """
    if sign_pos == 0:
        return True
    prev = text[sign_pos - 1]
    return not (prev.isalnum() or prev in ").]%")


def _count_sig_figs(mantissa: str) -> tuple[int, bool]:
    digits = mantissa.replace(",", "")
    has_point = "." in digits
    stripped = digits.replace(".", "").lstrip("0")
    if not stripped:
        return 1, False
    if has_point:
        return len(stripped), False
    # Integer: trailing zeros are ambiguous (e.g. "1500").
    return len(stripped), stripped.endswith("0")


def _build(m: re.Match, text: str) -> ParsedNumber:
    raw = m.group(0)
    notes: list[str] = []
    negative = False
    sign = m.group("sign")
    if sign is not None:
        if sign == "+":
            pass
        elif _sign_is_minus(text, m.start("sign")):
            negative = True
            if sign != "-":
                notes.append(f"minus_char_U+{ord(sign):04X}")
        # otherwise the dash is a range separator; the number itself is positive

    exponent = 0
    if m.group("pow10"):
        mantissa = "1"
        if m.group("p_sup"):
            exponent = int(m.group("p_sup").translate(SUPERSCRIPT))
        else:   # 10^-13, 10**-13
            ps = m.group("p_sign") or "+"
            exponent = int(m.group("p_digits")) * (-1 if ps in MINUS_CHARS and ps != "+" else 1)
        decimals = 0
        notes.append("bare_power_of_ten")
    else:
        mantissa = m.group("mantissa")
        decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
        if m.group("e_digits"):
            es = m.group("e_sign") or "+"
            exponent = int(m.group("e_digits")) * (-1 if es in MINUS_CHARS and es != "+" else 1)
            if re.search(r"\s", m.group(0)):
                notes.append("spaced_exponent")
        elif m.group("x_digits") or m.group("x_sup"):
            if m.group("x_sup"):
                exponent = int(m.group("x_sup").translate(SUPERSCRIPT))
            else:
                xs = m.group("x_sign") or "+"
                exponent = int(m.group("x_digits")) * (-1 if xs in MINUS_CHARS and xs != "+" else 1)
                tail = m.group(0)[m.group(0).rfind("10"):]
                if re.fullmatch(r"10[−\-+]?\d+\S*", tail.split()[0] if tail.split() else ""):
                    # "× 10−13" / "×1013": a superscript flattened by text extraction
                    notes.append("flattened_exponent")
        if "," in mantissa:
            notes.append("thousands_separator")

    try:
        value = Decimal(mantissa.replace(",", "")).scaleb(exponent)
    except InvalidOperation:
        return ParsedNumber(raw=raw, value=None, status="failed", notes=["invalid_mantissa"])
    if negative:
        value = -value

    sig, ambiguous = _count_sig_figs(mantissa)
    if ambiguous:
        notes.append("ambiguous_trailing_zeros")

    return ParsedNumber(
        raw=raw, value=value, start=m.start(), end=m.end(), mantissa=mantissa,
        exponent=exponent, decimals=decimals, sig_figs=sig, unit=m.group("unit"), notes=notes,
    )


def find_numbers(text: str) -> list[ParsedNumber]:
    """Find all standalone numbers in ``text`` with their offsets.

    Numbers immediately preceded by a letter, digit, underscore or '.' are skipped
    (e.g. ``SDK12.4``, ``Fig.10``, ``x2``), because they are identifiers rather than values.
    """
    out: list[ParsedNumber] = []
    for m in NUMBER_RE.finditer(text):
        body_start = m.start("pow10") if m.group("pow10") else m.start("mantissa")
        if m.group("sign") is None and body_start > 0:
            prev = text[body_start - 1]
            if prev.isalnum() or prev in "_.":
                continue
        if m.group("sign") is not None and m.start() > 0 and text[m.start() - 1] in "_.":
            continue
        out.append(_build(m, text))
    return out


DECIMAL_COMMA = re.compile(r"^[−\-+]?\d+,\d+$")


def uses_decimal_comma(tokens: list[str]) -> bool:
    """Do these cells (one table or column) write decimals with a comma (``3,14``)? Only when
    no cell uses a decimal point and at least one comma group is not three digits long, so
    ``1,234`` (a thousands separator) stays a thousands separator."""
    toks = [t.strip() for t in tokens if t and t.strip()]
    if not toks or any("." in t for t in toks):
        return False
    commas = [t for t in toks if DECIMAL_COMMA.match(t)]
    return bool(commas) and any(len(t.split(",")[1]) != 3 for t in commas)


def parse_number(token: str, decimal_comma: bool = False) -> ParsedNumber:
    """``decimal_comma``: the token comes from a table that writes ``3,14`` for 3.14 (see
    ``uses_decimal_comma``); the comma is then read as the decimal point."""
    if decimal_comma and DECIMAL_COMMA.match(token.strip()):
        p = parse_number(token.strip().replace(",", "."))
        p.raw = token
        p.notes.append("decimal_comma")
        return p
    return _parse_number(token)


def _parse_number(token: str) -> ParsedNumber:
    """Parse a single token such as a table cell: ``'−105.214'``, ``'1.85 ± 0.02'``, ``'≈5 %'``."""
    s = token.strip()
    qualifier = None
    if s and s[0] in _QUALIFIERS:
        qualifier = _QUALIFIERS[s[0]]
        s = s[1:].lstrip()

    uncertainty = None
    if "±" in s:
        left, right = s.split("±", 1)
        unc = find_numbers(right.strip())
        if unc:
            uncertainty = abs(unc[0].value) if unc[0].value is not None else None
        s = left.strip()

    # allow "81 %" / "5 ms" with a single space before the unit
    s = re.sub(r"(?<=\d)\s(?=(%|‰|[A-Za-zµμ°Ω]))", "", s)

    m = NUMBER_RE.fullmatch(s)
    if not m:
        return ParsedNumber(raw=token, value=None, status="failed", notes=["no_number"])
    pn = _build(m, s)
    pn.raw = token
    pn.start = pn.end = None
    pn.qualifier = qualifier
    pn.uncertainty = uncertainty
    return pn
