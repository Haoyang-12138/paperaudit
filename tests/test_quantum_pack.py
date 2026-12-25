"""Quantum optics pack (DOM-06): new bounds, each with a positive and a negative case."""
from __future__ import annotations

import pytest

from paperaudit.detectors import execute
from paperaudit.detectors.base import DetectorContext
from paperaudit.detectors.t0.physics import PhysicsBounds

BASE = "We characterise a quantum-dot single-photon source in a micropillar cavity. "


def _rules(text: str) -> set[str]:
    run = execute(PhysicsBounds(), DetectorContext(doc_id="D", available={"text"},
                                                   text=BASE + text))
    return {r for f in run.findings for r in
            ("indistinguishability_bound", "efficiency_bound", "purity_vs_g2", "t2_vs_t1")
            if r in f.observed}


@pytest.mark.parametrize("text,rule", [
    ("The two-photon indistinguishability of 1.08 was measured.", "indistinguishability_bound"),
    ("The collection efficiency of 112 % is the highest reported.", "efficiency_bound"),
    ("We obtain g(2)(0) = 0.021 and a single-photon purity of 92.5 %.", "purity_vs_g2"),
    ("The spin has T1 = 2.0 µs and T2 = 6.5 µs under echo.", "t2_vs_t1"),
])
def test_violations_are_found(text: str, rule: str) -> None:
    assert rule in _rules(text)


@pytest.mark.parametrize("text", [
    "The two-photon indistinguishability of 0.97 was measured.",
    "The collection efficiency of 85 % is the highest reported.",
    "We obtain g(2)(0) = 0.021 and a single-photon purity of 97.9 %.",
    "The spin has T1 = 2.0 µs and T2 = 3.5 µs under echo.",
])
def test_consistent_values_pass(text: str) -> None:
    assert _rules(text) == set()
