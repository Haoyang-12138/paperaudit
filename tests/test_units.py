"""domain.unit_conversion: synthetic known-positive and known-negative fixtures."""
from __future__ import annotations

from paperaudit.detectors import execute
from paperaudit.detectors.base import DetectorContext
from paperaudit.detectors.t0.units import UnitConversion, check_pair


def _run(text: str) -> tuple[int, list[str]]:
    r = execute(UnitConversion(), DetectorContext(doc_id="D", available={"text"}, text=text))
    return r.n_tested, [f.observed for f in r.findings]


def test_consistent_conversions_pass() -> None:
    text = ("The yield strength is 250 MPa (36.3 ksi). Plates 0.5 in (12.7 mm) thick were "
            "heated to 100 °C (212 °F) under a load of 10 kN (2248 lbf).")
    assert _run(text) == (4, [])


def test_changed_number_found() -> None:
    n, f = _run("The yield strength is 250 MPa (41.2 ksi) after ageing.")
    assert n == 1 and len(f) == 1 and "36.26" in f[0]


def test_metric_pairs_checked_other_kinds_not() -> None:
    assert _run("A 10 mm (1 cm) gap; heated to 300 K (27 °C).") == (2, [])
    assert _run("A load of 5 MPa (3 kN) and 2 mm (2 mm).") == (0, [])


def test_temperature_and_rounding() -> None:
    assert check_pair("-40", "°C", "-40", "°F") == (True, -40.0)
    ok, want = check_pair("25", "°C", "90", "°F")
    assert not ok and abs(want - 77) < 1e-9


def test_xps_reference() -> None:
    ok = "Binding energies were calibrated to the C 1s peak at 284.8 eV."
    assert _run(ok) == (1, [])
    n, f = _run("Spectra were charge corrected using the C 1s line at 286.9 eV.")
    assert n == 1 and "286.9" in f[0]
    assert _run("The C 1s spectrum shows a C=O component at 288.6 eV.") == (0, [])
