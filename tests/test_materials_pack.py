"""Materials pack (DOM-05): new bounds, positive and negative cases."""
from __future__ import annotations

import pytest

from paperaudit.detectors import execute
from paperaudit.detectors.base import DetectorContext
from paperaudit.detectors.t0.physics import PhysicsBounds

BASE = "We measure the elastic properties of sintered alloy samples. "
NEW = ("poisson_ratio_bound", "relative_density_bound", "porosity_bound")


def _rules(text: str) -> set[str]:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"},
                                                   text=BASE + text))
    return {r for f in run.findings for r in NEW if r in f.observed}


@pytest.mark.parametrize("text,rule", [
    ("The measured Poisson's ratio of 0.62 is typical.", "poisson_ratio_bound"),
    ("A relative density of 103.5 % was achieved after sintering.", "relative_density_bound"),
    ("The porosity of 112 % was measured by CT.", "porosity_bound"),
])
def test_violations(text: str, rule: str) -> None:
    assert rule in _rules(text)


@pytest.mark.parametrize("text", [
    "The measured Poisson's ratio of 0.296 is typical.",
    "An auxetic lattice gave a Poisson's ratio of -1.4 in this direction.",
    "A relative density of 98.7 % was achieved after sintering.",
    "The porosity of 12 % was measured by CT.",
])
def test_consistent(text: str) -> None:
    assert _rules(text) == set()
