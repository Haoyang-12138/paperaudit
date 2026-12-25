from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace as NS

from paperaudit.detectors.text_refs import apply


def val(loc: str, v: str) -> NS:
    return NS(anchor=NS(locator=loc), parsed=Decimal(v))


def test_text_number_checked_in_cited_table_and_figure():
    values = [val("Table 2, row 'Ours', col 'RMSE'", "0.312"),
              val("Table 2, row 'Base', col 'RMSE'", "0.457")]
    curves = [NS(status="ok", figure="Fig. 4", points=[(1.0, 88.1), (2.0, 91.7)])]
    text = ("Our method reaches an RMSE of 0.31 as shown in Table 2. "
            "The base model gives 0.52 in Table 2. "
            "The accuracy rises to 92 % at the second step (Fig. 4b). "
            "It peaks at 97.5 % (Fig. 4). Unrelated sentence with 12.5 and no source.")
    got = {f.extra["number"] for f in apply("D", text, values, curves)}
    assert got == {"0.52", "97.5"}


def test_unextracted_source_is_skipped():
    assert apply("D", "The error is 0.52 (Table 3).", [val("Table 2, row", "0.1")], []) == []


def _base() -> list[NS]:
    return [val("Table 2, row 'Ours', col 'RMSE'", "0.312"),
            val("Table 2, row 'Base', col 'RMSE'", "0.457")]


def test_percentage_change_of_two_table_values_is_derived():
    # (0.457 - 0.312) / 0.457 = 31.7 %
    text = "As Table 2 shows, our method reduces the RMSE by 31.7% relative to the base model."
    assert apply("D", text, _base(), []) == []


def test_ratio_with_cue_is_derived():
    text = "In Table 2 the base error is 1.46 times that of our method on the test set."
    assert apply("D", text, _base(), []) == []


def test_derived_needs_wording_and_a_match():
    # no derived-quantity wording: the number must be a printed value
    no_cue = "Table 2 lists an RMSE of 31.7% for the reference configuration in the test."
    assert {f.extra["number"] for f in apply("D", no_cue, _base(), [])} == {"31.7%"}
    # wording, but no pair of printed values gives it
    wrong = "As Table 2 shows, our method reduces the RMSE by 44.0% relative to the base model."
    assert {f.extra["number"] for f in apply("D", wrong, _base(), [])} == {"44.0%"}


def test_flattened_table_of_pairs_is_not_prose():
    values = [val("Table 2, row 'LS', col 'l'", "1.378731")]
    body = ("Method Angle ( ◦ ) 0.1 0.5 (0.079, 0.611) LS 1 (0.128, 1.112) Rotation 0.5 "
            "(0.225, 1.008) Proposed 0.5 (0.085, 0.594) method 1 (0.122, 1.083) see Table 2.")
    assert apply("D", body, values, []) == []


def test_scientific_notation_in_text_against_table() -> None:
    values = [val("Table 1, row '1000 s', col 'ADEV'", "2.1E-13"),
              val("Table 1, row '10 s', col 'ADEV'", "8.4E-13")]
    text = ("Table 1 shows that the instability reaches 2.1 × 10−13 at the longest averaging time. "
            "For the shorter averaging time the value given in Table 1 is 9.4 × 10^-13 instead.")
    got = {f.extra["number"] for f in apply("D", text, values, [])}
    assert got == {"9.4 × 10^-13"}
