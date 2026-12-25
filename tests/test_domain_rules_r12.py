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
