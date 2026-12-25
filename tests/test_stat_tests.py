"""consistency.stat_tests: reported statistics recomputed (known positives and negatives)."""
from __future__ import annotations

from paperaudit.detectors.stats_text import apply, p_value


def test_p_values_match_reference_values() -> None:
    # reference values from standard tables (two-tailed t, upper-tail F and χ²)
    assert abs(p_value("t", 2.228, 10, None) - 0.05) < 2e-4
    assert abs(p_value("F", 3.354, 2, 27) - 0.05) < 2e-4
    assert abs(p_value("chi2", 3.841, 1, None) - 0.05) < 2e-4
    assert abs(p_value("z", 1.96, None, None) - 0.05) < 2e-4


def test_consistent_reports_pass() -> None:
    text = ("The groups differed, t(12) = 2.31, p = .040, and the ANOVA gave "
            "F(2, 27) = 4.10, p < .05; the fit was poor, χ2(3) = 9.4, p = .02; "
            "correlation r(28) = .41, p = .02 and z = 2.10, p = .036.")
    f, n = apply("D", text)
    assert n == 5 and f == []


def test_inconsistent_p_is_minor_and_decision_error_is_major() -> None:
    f, n = apply("D", "We found t(12) = 2.31, p = .010 for the treatment.")
    assert n == 1 and len(f) == 1 and f[0].severity.value == "minor"
    f, n = apply("D", "The effect was significant, t(30) = 1.20, p < .05, in all runs.")
    assert len(f) == 1 and f[0].severity.value == "major" and f[0].extra["decision_error"]


def test_rounding_and_one_tailed_are_not_errors() -> None:
    # t = 1.70 with df 20: two-tailed p ≈ 0.105, one-tailed ≈ 0.052
    f, _ = apply("D", "A one-tailed test gave t(20) = 1.70, p = .052.")
    assert f == []
    f, _ = apply("D", "We report t(20) = 1.7, p = .10.")      # 1.65–1.75 covers it
    assert f == []


def test_agent_tool_recomputes_a_test(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from paperaudit.agent.tools import Toolbox

    tb = Toolbox({}, tmp_path / "inv" / "log.jsonl")
    r = tb.call("recompute_test", kind="t", statistic="2.31", df1=12)
    assert r["p_min"] < 0.0395 < r["p_max"] and r["p_max"] < 0.05
    bad = tb.call("recompute_test", kind="t", statistic="2.31")
    assert "error" in bad


def test_scientific_notation_p_values() -> None:
    from paperaudit.detectors.stats_text import apply

    ok = "The effect held, t(40) = 5.0, p = 1.2e-5, in all runs; also t(40) = 5.0, p = 1.2 × 10−5."
    found, n = apply("D", ok)
    assert n == 2 and found == []
    bad = "The effect held, t(40) = 5.0, p = 3 × 10^-4, in all runs."
    found, n = apply("D", bad)
    assert n == 1 and len(found) == 1 and found[0].severity.value == "minor"
    flipped = "No effect was seen, t(40) = 1.2, p = 2 × 10^-3, which we report."
    found, _ = apply("D", flipped)
    assert len(found) == 1 and found[0].severity.value == "major"
