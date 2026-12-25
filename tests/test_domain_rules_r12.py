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
