"""domain.unit_conversion and domain.xps_reference — engineering units and XPS charge reference.

* **Unit conversions printed in parentheses** ("250 MPa (36.3 ksi)", "1.5 in (38 mm)",
  "100 °C (212 °F)") are recomputed from the exact definitions of the units (1 in = 25.4 mm,
  1 lb = 0.45359237 kg, 1 lbf = 4.4482216152605 N, 1 psi = 6.894757293168 kPa). A converted
  value more than 3 % off (after the rounding of both printed values) is minor: one of the two
  numbers was changed without the other.
* **XPS charge reference.** Binding energies are usually referenced to adventitious carbon
  C 1s, conventionally placed between 284.4 and 285.0 eV. A stated reference outside
  284.0–285.5 eV shifts every binding energy in the paper and is minor.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from ...models import Anchor, Category, DetectorRun, Severity, Tier
from ..base import DetectorContext, register
from ..tablekit import make_run, new_finding

LBF = 4.4482216152605
PSI_KPA = 6.894757293168
# unit → (dimension, factor to the SI-like base); temperature handled separately
UNITS: dict[str, tuple[str, float]] = {
    "mm": ("length", 1e-3), "cm": ("length", 1e-2), "m": ("length", 1.0),
    "km": ("length", 1e3), "in": ("length", 0.0254), "inch": ("length", 0.0254),
    "inches": ("length", 0.0254), "ft": ("length", 0.3048), "mi": ("length", 1609.344),
    "g": ("mass", 1e-3), "kg": ("mass", 1.0), "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237), "oz": ("mass", 0.028349523125),
    "N": ("force", 1.0), "kN": ("force", 1e3), "lbf": ("force", LBF), "kip": ("force", LBF * 1e3),
    "kips": ("force", LBF * 1e3),
    "Pa": ("pressure", 1.0), "kPa": ("pressure", 1e3), "MPa": ("pressure", 1e6),
    "GPa": ("pressure", 1e9), "psi": ("pressure", PSI_KPA * 1e3),
    "ksi": ("pressure", PSI_KPA * 1e6), "Msi": ("pressure", PSI_KPA * 1e9),
    "bar": ("pressure", 1e5),
    "J": ("energy", 1.0), "kJ": ("energy", 1e3), "ft·lbf": ("energy", 0.3048 * LBF),
    "ft-lbf": ("energy", 0.3048 * LBF), "ft-lb": ("energy", 0.3048 * LBF),
    "°C": ("temperature", 1.0), "℃": ("temperature", 1.0), "°F": ("temperature", 1.0),
    "K": ("temperature", 1.0),
}
NUM = r"(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)"
UNIT = "|".join(sorted((re.escape(u) for u in UNITS), key=len, reverse=True))
PAIR = re.compile(NUM + r"\s*(" + UNIT + r")\s*\(\s*(?:≈|~|about\s+)?" + NUM + r"\s*(" + UNIT
                  + r")\s*\)")
C1S = re.compile(r"C\s*1s[^.;]{0,60}?(\d{3}(?:\.\d+)?)\s*eV", re.IGNORECASE)
REFERENCE = re.compile(r"calibrat|referenc|charge correct|charge shift|adventitious",
                       re.IGNORECASE)
TOL = 0.03


def _half(raw: str) -> float:
    raw = raw.replace(",", "")
    dec = len(raw.split(".")[1]) if "." in raw else 0
    return 0.5 * 10 ** -dec


def _to_kelvin(v: float, unit: str) -> float:
    if unit in ("°C", "℃"):
        return v + 273.15
    if unit == "°F":
        return (v - 32) * 5 / 9 + 273.15
    return v


def check_pair(a: str, ua: str, b: str, ub: str) -> tuple[bool, float] | None:
    """(consistent, expected value of b in ub); None when the two units are the same or of
    different kinds (nothing to convert)."""
    if ua == ub or UNITS[ua][0] != UNITS[ub][0]:
        return None
    va, vb = float(a.replace(",", "")), float(b.replace(",", ""))
    ha, hb = _half(a), _half(b)
    if UNITS[ua][0] == "temperature":
        k = _to_kelvin(va, ua)
        conv = (k - 273.15 if ub in ("°C", "℃") else
                (k - 273.15) * 9 / 5 + 32 if ub == "°F" else k)
        slope = 1.8 if ub == "°F" else (1 / 1.8 if ua == "°F" else 1.0)
        width = ha * slope + hb + TOL * max(abs(conv), 1.0) / 3
        return abs(conv - vb) <= width, conv
    conv = va * UNITS[ua][1] / UNITS[ub][1]
    width = ha * UNITS[ua][1] / UNITS[ub][1] + hb + TOL * abs(conv)
    return abs(conv - vb) <= width, conv


@register
class UnitConversion:
    """Parenthetical unit conversions that their own numbers do not give; XPS C 1s reference
    outside the conventional range."""

    id = "domain.unit_conversion.v1"
    tier = Tier.T0
    requires = frozenset({"text"})
    description = "parenthetical unit conversions recomputed; XPS C 1s charge reference range"

    def applicable(self, ctx: DetectorContext) -> bool:
        return bool(ctx.text)

    def run(self, ctx: DetectorContext) -> DetectorRun:
        text = (ctx.text or "").replace("\n", " ")
        tested, findings = 0, []
        for m in PAIR.finditer(text):
            a, ua, b, ub = m.groups()
            got = check_pair(a, ua, b, ub)
            if got is None:
                continue
            tested += 1
            ok, want = got
            if not ok:
                findings.append(self._f(ctx, m.group(0), (
                    f"{a} {ua} is printed as {b} {ub}, but {a} {ua} = {want:.4g} {ub}"),
                    "a printed conversion equals the converted value within rounding",
                    {"expected": want}))
        for m in C1S.finditer(text):
            window = text[max(0, m.start() - 120):m.end() + 60]
            if not REFERENCE.search(window):
                continue
            tested += 1
            v = Decimal(m.group(1))
            if not Decimal("284.0") <= v <= Decimal("285.5"):
                findings.append(self._f(ctx, m.group(0), (
                    f"XPS binding energies referenced to C 1s at {v} eV, outside the "
                    "conventional 284.0–285.5 eV"),
                    "adventitious-carbon C 1s reference between 284.4 and 285.0 eV",
                    {"c1s_ev": str(v)}))
        return make_run(self, ctx.doc_id, tested, findings,
                        "unit conversions printed in parentheses; stated XPS C 1s references")

    def _f(self, ctx: DetectorContext, quote: str, observed: str, expected: str,
           extra: dict[str, Any]) -> Any:
        return new_finding(
            ctx.doc_id, self.id, category=Category.numeric_inconsistency,
            severity=Severity.minor,
            anchors=[Anchor(doc_id=ctx.doc_id, locator="text", verbatim=quote[:200])],
            observed=observed, expected=expected,
            benign_explanations_tried=["rounding of both printed values, 3 % allowance"],
            missing=["which of the two numbers is the measured one?"], extra=extra)
