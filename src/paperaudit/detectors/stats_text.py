"""consistency.stat_tests — reported test statistics recomputed from their degrees of freedom
(statcheck-style, DET-03).

Text such as "t(12) = 2.31, p = .040", "F(2, 27) = 4.10, p < .05", "χ²(3) = 9.4, p = .02",
"r(28) = .41, p = .02" or "z = 2.10, p = .036" states a statistic, its degrees of freedom and
a p value. The p value is recomputed (two-tailed for t, r and z; upper tail for F and χ²) over
the whole rounding interval of the printed statistic, so rounding never triggers a hit:

* the printed p lies outside that range (for "p = x", outside x's own rounding) → minor;
* the inconsistency crosses 0.05 (printed significant, recomputed not, or the reverse) — a
  decision error → major.

Only the standard library is used (regularised incomplete beta and gamma functions).
One-tailed tests stated as such ("one-tailed", "one-sided") are recomputed one-tailed.
"""

from __future__ import annotations

import math
import re
import uuid
from typing import Any

from ..models import Anchor, Category, Finding, Severity, Status

NUM = r"[-−]?\d*\.?\d+"
SCI_P = (r"\d(?:\.\d+)?\s*(?:[×x·]\s*10\s*\^?\s*[−-]\s*\d+|[eE]\s*[−-]\s*\d+)"
         r"|10\s*\^?\s*[−-]\s*\d+")
P = (r"p\s*(?P<rel>[=<>≤≥]|<=|>=)\s*(?P<p>" + SCI_P + r"|0?\.\d+(?!\d)|1(?:\.0+)?(?!\d|\.\d))")
PATTERNS = {
    "t": re.compile(rf"\bt\s*\(\s*(?P<d1>\d+(?:\.\d+)?)\s*\)\s*=\s*(?P<v>{NUM})\s*,\s*{P}", re.IGNORECASE),
    "F": re.compile(rf"\bF\s*\(\s*(?P<d1>\d+)\s*,\s*(?P<d2>\d+(?:\.\d+)?)\s*\)\s*=\s*"
                    rf"(?P<v>{NUM})\s*,\s*{P}"),
    "chi2": re.compile(rf"(?:χ\s*2|χ²|chi\s*-?\s*square[d]?|chi2|X2)\s*\(\s*(?P<d1>\d+)"
                       rf"(?:\s*,\s*N\s*=\s*\d+)?\s*\)\s*=\s*(?P<v>{NUM})\s*,\s*{P}", re.IGNORECASE),
    "r": re.compile(rf"\br\s*\(\s*(?P<d1>\d+)\s*\)\s*=\s*(?P<v>{NUM})\s*,\s*{P}"),
    "z": re.compile(rf"\bz\s*=\s*(?P<v>{NUM})\s*,\s*{P}"),
}
ONE_TAILED = re.compile(r"one[- ](tailed|sided)", re.IGNORECASE)


# ── special functions (Numerical Recipes, double precision) ────────────────────────────────

def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e300
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-12:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + \
        b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbt) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1 - x) / b


def gammaq(a: float, x: float) -> float:
    """Regularised upper incomplete gamma Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1:
        ap, s, delta = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1
            delta *= x / ap
            s += delta
            if abs(delta) < abs(s) * 1e-14:
                break
        return 1.0 - s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    b = x + 1 - a
    c, d = 1e300, 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1 / (d if abs(d) > 1e-300 else 1e-300)
        c = b + an / c if abs(c) > 1e-300 else 1e300
        de = d * c
        h *= de
        if abs(de - 1) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def p_value(kind: str, v: float, d1: float | None, d2: float | None, tails: int = 2) -> float:
    if kind == "t":
        assert d1 is not None
        p2 = betainc(d1 / 2, 0.5, d1 / (d1 + v * v))
        return p2 if tails == 2 else p2 / 2
    if kind == "r":
        assert d1 is not None
        if abs(v) >= 1:
            return 0.0
        t = v * math.sqrt(d1 / (1 - v * v))
        return p_value("t", t, d1, None, tails)
    if kind == "z":
        p2 = math.erfc(abs(v) / math.sqrt(2))
        return p2 if tails == 2 else p2 / 2
    if kind == "F":
        assert d1 is not None and d2 is not None
        return betainc(d2 / 2, d1 / 2, d2 / (d2 + d1 * v)) if v > 0 else 1.0
    if kind == "chi2":
        assert d1 is not None
        return gammaq(d1 / 2, v / 2) if v > 0 else 1.0
    raise ValueError(kind)


def _half(raw: str) -> float:
    s = raw.replace("−", "-")
    dec = len(s.split(".")[1]) if "." in s else 0
    return 0.5 * 10 ** -dec


def _p_reported(raw: str) -> tuple[float, float]:
    """Reported p and half its last-place unit; scientific notation ('3 × 10^-4', '2.1e-5',
    '10−6') through the number parser, so the unit is 10^-5 for '3 × 10^-4', not 1."""
    if not re.search(r"10\s*\^?\s*[−-]|[eE]\s*[−-]", raw):
        return float(raw), _half(raw)
    from ..extract.numparse import parse_number

    norm = re.sub(r"^10", "1 × 10", raw.strip()) if raw.strip().startswith("10") else raw
    pn = parse_number(norm.replace("·", "×"))
    iv = pn.interval() if pn.value is not None else None
    if pn.value is None or iv is None:
        raise ValueError(raw)
    return float(pn.value), float(iv[1] - iv[0]) / 2


def _p_range(kind: str, raw: str, d1: float | None, d2: float | None,
             tails: int) -> tuple[float, float]:
    v = abs(float(raw.replace("−", "-")))
    h = _half(raw)
    ps = [p_value(kind, max(x, 0.0), d1, d2, tails) for x in (v - h, v + h)]
    return min(ps), max(ps)


def check(kind: str, m: re.Match[str], tails: int) -> dict[str, Any] | None:
    """None if consistent; else the recomputed range and whether 0.05 is crossed."""
    d1 = float(m.group("d1")) if "d1" in m.groupdict() and m.group("d1") else None
    d2 = float(m.group("d2")) if "d2" in m.groupdict() and m.group("d2") else None
    lo, hi = _p_range(kind, m.group("v"), d1, d2, tails)
    rel = m.group("rel").replace("<=", "≤").replace(">=", "≥")
    pr, ph = _p_reported(m.group("p"))
    if rel == "=":
        ok = not (hi < pr - ph or lo > pr + ph)
        claimed_sig, actual_sig = pr < 0.05, hi < 0.05
        actual_nonsig = lo >= 0.05
    elif rel in ("<", "≤"):
        ok = lo < pr if rel == "<" else lo <= pr
        claimed_sig, actual_sig, actual_nonsig = pr <= 0.05, hi < 0.05, lo >= 0.05
    else:
        ok = hi > pr if rel == ">" else hi >= pr
        claimed_sig, actual_sig, actual_nonsig = False, hi < 0.05, lo >= 0.05
    if ok:
        return None
    decision = (claimed_sig and actual_nonsig) or (not claimed_sig and actual_sig)
    return {"lo": lo, "hi": hi, "decision_error": decision, "rel": rel, "p": pr}


def apply(doc_id: str, text: str) -> tuple[list[Finding], int]:
    """Findings, and the number of reported tests recomputed."""
    flat = re.sub(r"\s+", " ", text)
    out: list[Finding] = []
    tested = 0
    for kind, pat in PATTERNS.items():
        for m in pat.finditer(flat):
            ctx = flat[max(0, m.start() - 200): m.end() + 60]
            tails = 1 if ONE_TAILED.search(ctx) and kind in ("t", "r", "z") else 2
            try:
                r = check(kind, m, tails)
            except ValueError:      # a value the parser cannot read: not tested
                continue
            tested += 1
            if r is None:
                continue
            what = m.group(0)
            out.append(Finding(
                finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=doc_id,
                category=Category.statistical_anomaly, status=Status.candidate,
                severity=Severity.major if r["decision_error"] else Severity.minor,
                detector="consistency.stat_tests.v1",
                anchors=[Anchor(doc_id=doc_id, locator="text", verbatim=what)],
                observed=(f"“{what}”: the statistic and its degrees of freedom give "
                          f"p = {r['lo']:.3g}–{r['hi']:.3g} ({tails}-tailed)"
                          + ("; the reported significance at 0.05 is reversed"
                             if r["decision_error"] else "")),
                expected="a reported p value follows from its test statistic",
                benign_explanations_tried=["rounding of the statistic and of p",
                                           "one-tailed tests when stated"],
                missing=["is the test one-tailed, corrected (Bonferroni …) or exact?",
                         "check the statistic and degrees of freedom in the source"],
                extra={"kind": kind, **r},
            ))
    return out, tested
