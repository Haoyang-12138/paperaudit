"""Caption identity, common numbers and shifted copies across papers (synthetic)."""
from __future__ import annotations

import random
from types import SimpleNamespace as NS

from paperaudit.fingerprint.corpus import _shifted_copy, common_number, identity_consistent


def test_caption_identity() -> None:
    v, d = identity_consistent("Fig. 2. Link stability over 800 km of fibre.",
                               "Fig. 5. Field link stability over 120 km.")
    assert v is False and d["distance"]["consistent"] is False
    v, _ = identity_consistent("Fig. 2. Stability over 800 km at 300 K.",
                               "Fig. 4. Stability over 800.4 km.")
    assert v is True
    assert identity_consistent("Fig. 1. Results.", "Fig. 3. Results over 50 km.")[0] is None


def test_common_numbers() -> None:
    assert common_number("273.15") and common_number("2019") and common_number("1024")
    assert not common_number("-31.427") and not common_number("2.0193")


def _series(seed: int, n: int = 300) -> list[tuple[float, float]]:
    rnd = random.Random(seed)
    return [(i * 0.1, 0.02 * i + rnd.gauss(0, 1)) for i in range(n)]


def test_shifted_copy_across_papers() -> None:
    base = _series(1)
    shifted = [(x + 3.0, y + 5.0) for x, y in base]
    a = NS(kind="line", points=base)
    b = NS(kind="line", points=shifted)
    assert _shifted_copy(a, b) is not None
    c = NS(kind="line", points=_series(2))
    assert _shifted_copy(a, c) is None
    assert _shifted_copy(NS(kind="markers", points=base), b) is None
