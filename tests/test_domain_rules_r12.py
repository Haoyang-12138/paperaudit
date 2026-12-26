"""Domain rules added in the 8-hour run, round 12 (DOM-01/03/06): positive and negative."""
from __future__ import annotations

import pytest

from paperaudit.detectors import execute
from paperaudit.detectors.base import DetectorContext
from paperaudit.detectors.t0.physics import PhysicsBounds

RULES = ("rms_vs_quantisation", "mdev_vs_adev", "split_sum", "train_split_size", "key_vs_sifted")


def _rules(text: str) -> set[str]:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"}, text=text))
    return {r for f in run.findings for r in RULES if r in f.observed}


@pytest.mark.parametrize("text,rule", [
    ("The time-interval counter resolution is 20 ps. The link shows 1.2 ps RMS jitter.",
     "rms_vs_quantisation"),
    (("The dataset contains 1000 images. 700 images are used for training, 200 images are used "
     "for validation and 300 images are used for testing."), "split_sum"),
    ("The dataset contains 1000 images. 1200 images are used for training.",
     "train_split_size"),
    ("The sifted key rate is 12 kbps and the secret key rate reaches 15 kbps.", "key_vs_sifted"),
])
def test_violations_are_found(text: str, rule: str) -> None:
    assert rule in _rules(text)


@pytest.mark.parametrize("text", [
    "The time-interval counter resolution is 20 ps. The link shows 6.1 ps RMS jitter.",
    ("The counter resolution is 20 ps; with averaging over 1000 shots the link shows 1.2 ps "
     "RMS jitter."),
    ("The dataset contains 1000 images. 700 images are used for training, 100 images are used "
     "for validation and 200 images are used for testing."),
    "The sifted key rate is 12 kbps and the secret key rate reaches 3.1 kbps.",
])
def test_consistent_or_explained_text_passes(text: str) -> None:
    assert _rules(text) == set()


R13 = ("latency_vs_frame_period", "frame_rate_vs_refresh", "thermal_conductivity_bound",
       "density_bound")


def _r13(text: str) -> set[str]:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"}, text=text))
    return {r for f in run.findings for r in R13 if r in f.observed}


@pytest.mark.parametrize("text,rule", [
    ("The system runs at 60 fps with an end-to-end latency of 9.5 ms.",
     "latency_vs_frame_period"),
    ("The panel shows 240 fps although its refresh rate is 120 Hz.", "frame_rate_vs_refresh"),
    ("The sintered ceramic reaches a thermal conductivity of 5200 W/(m·K).",
     "thermal_conductivity_bound"),
    ("The alloy has a density of 24.1 g/cm3 after pressing.", "density_bound"),
])
def test_r13_violations(text: str, rule: str) -> None:
    assert rule in _r13(text)


@pytest.mark.parametrize("text", [
    "The system runs at 60 fps with an end-to-end latency of 35 ms.",
    "With per-line scan-out the display latency of 4 ms at 60 fps is possible.",
    "The panel shows 120 fps at a refresh rate of 120 Hz.",
    "The ceramic reaches a thermal conductivity of 180 W/(m·K).",
    "Suspended graphene reaches a thermal conductivity of 5000 W/(m·K).",
    "The alloy has a density of 7.85 g/cm3.",
])
def test_r13_consistent(text: str) -> None:
    assert _r13(text) == set()


def _keyrule(text: str) -> bool:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"}, text=text))
    return any("key_rate_formula" in f.observed for f in run.findings)


def test_key_rate_formula() -> None:
    # QBER 5 %: h = 0.286, so at most 71.4 % of the sifted bits survive
    base = "The sifted key rate is 10 kbps with a QBER of 5 %. The secret key rate is {} kbps."
    assert _keyrule(base.format("9.0"))
    assert not _keyrule(base.format("4.2"))
    assert not _keyrule(base.format("9.0") + " We use a continuous-variable protocol.")


def test_binary_entropy() -> None:
    from paperaudit.detectors.t0.physics import _h2

    assert _h2(0) == 0 and _h2(1) == 0 and abs(_h2(0.5) - 1) < 1e-12
    assert abs(_h2(0.11) - 0.4999) < 1e-3


def _bragg(text: str) -> bool:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"}, text=text))
    return any("bragg_cu_ka" in f.observed for f in run.findings)


def test_bragg_cu_ka() -> None:
    # Cu Kα: 2θ = 38.2° gives d = 2.354 Å (Al(111) ≈ 2.338 Å, within 2 %)
    assert not _bragg("XRD (Cu Kα) shows a peak at 2θ = 38.2°, d-spacing of 2.35 Å.")
    assert not _bragg("A peak at 2θ = 38.2° and a peak at 2θ = 44.5°; d-spacing of 0.203 nm.")
    assert _bragg("XRD (Cu Kα) shows a peak at 2θ = 38.2° with d-spacing of 2.90 Å.")
    assert not _bragg("HRTEM lattice fringes give d = 0.29 nm; XRD peak at 2θ = 38.2°.")


def _hit(text: str, rule: str) -> bool:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"}, text=text))
    return any(rule in f.observed for f in run.findings)


def test_cv_excess_noise_bound() -> None:
    cv = "In our continuous-variable QKD system the secret key rate is 2.1 kbps "
    assert _hit(cv + "with an excess noise of 2.4 SNU.", "cv_excess_noise_bound")
    assert not _hit(cv + "with an excess noise of 12 mSNU.", "cv_excess_noise_bound")
    # not a CV protocol named: rule not applied
    assert not _hit("The secret key rate is 2.1 kbps with an excess noise of 2.4 SNU.",
                    "cv_excess_noise_bound")


def test_tds_redhead() -> None:
    # Tp = 600 K, beta = 10 K/min: Redhead gives about 172 kJ/mol
    base = ("Using the Redhead method, the desorption peak at 600 K for a heating rate of "
            "10 K/min gives a desorption energy of {} kJ/mol.")
    assert not _hit(base.format("172"), "tds_redhead")
    assert _hit(base.format("98"), "tds_redhead")
    assert not _hit(base.format("98").replace("Using the Redhead method, the", "The"),
                    "tds_redhead")                                     # Redhead not named
    assert not _hit(base.format("98") + " We use the Kissinger analysis.", "tds_redhead")
    celsius = base.format("172").replace("600 K", "326.85 °C")
    assert not _hit(celsius, "tds_redhead")                            # °C converted to K


def test_below_noise_floor() -> None:
    floor = "The noise floor of the measurement system is 5×10^-17 at 1000 s. "
    assert _hit(floor + "The link reaches an instability of 8×10^-19 at 1000 s.",
                "below_noise_floor")
    assert not _hit(floor + "The link reaches an instability of 9×10^-17 at 1000 s.",
                    "below_noise_floor")
    assert not _hit(floor + "After cross-correlation the link reaches an instability of "
                    "8×10^-19.", "below_noise_floor")
