"""Author-year reference lists (synthetic names and titles)."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from paperaudit.provenance.references import markers, parse_references


def _layout(lines: list[str]) -> Any:
    return SimpleNamespace(pages=[SimpleNamespace(lines=[SimpleNamespace(text=t)
                                                         for t in lines])])


AY = ["References",
      "Alder, J., Brook, K., 2019. A synthetic solver for imaginary",
      "  networks. Journal of Examples 12, 1-9.",
      "Birch, M., 2020a. Placeholder results on made-up data. Example Letters 3, 4-5.",
      "Birch, M., 2020b. More placeholder results. Example Letters 4, 1-2.",
      "Cedar, P. van, Dune, Q., 2021. Fictional benchmarks. doi:10.0000/example.1"]


def test_author_year_list_and_citations() -> None:
    refs = parse_references(_layout(AY))
    assert refs.style == "author_year"
    assert set(refs.entries) == {"Alder2019", "Birch2020a", "Birch2020b", "Cedar2021"}
    assert "imaginary networks" in refs.entries["Alder2019"].text
    assert refs.entries["Cedar2021"].doi == "10.0000/example.1"
    text = ("As in Alder and Brook (2019) and (Birch, 2020b), but unlike Smith et al. (2018) "
            "or Birch (2020).")
    assert markers(text, refs) == ["Alder2019", "Birch2020b"]
    assert markers("Birch et al. 2020a row", refs) == ["Birch2020a"]


def test_numbered_list_unchanged_and_prose_not_author_year() -> None:
    num = parse_references(_layout(["References", "[1] A. One, Title, 2019.",
                                    "[2] B. Two, Title, 2020.", "[3] C. Three, Title, 2021."]))
    assert num.style == "numbered" and markers("see [2, 3]", num) == ["2", "3"]
    prose = parse_references(_layout(["References", "The data were measured in 2020.",
                                      "We thank the reviewers.", "Funding: none."]))
    assert prose.style == "unsupported" and prose.entries == {}


def test_shared_data_author_year() -> None:
    from paperaudit.provenance.prior import shared_data_refs

    refs = parse_references(_layout(AY))
    text = ("We used the same fibre link as described in Alder and Brook (2019). "
            "Our results differ from Birch (2020a). "
            "Samples were taken from Birch (2020b) without change. "
            "The weather was the same as in Cedar (2021).")
    got = shared_data_refs(text, refs)
    assert set(got) == {"Alder2019", "Birch2020b"}
    assert shared_data_refs("The same link as in [4] was used.") == {
        "4": "The same link as in [4] was used."}


def test_doi_broken_across_lines() -> None:
    from paperaudit.provenance.references import doi_in

    assert doi_in("J. Electrochem. 54 (2024) https://doi.org/10.1007/s10800- 024-02177-x.") \
        == "10.1007/s10800-024-02177-x"
    assert doi_in("doi: 10.1016/S0013- 4686(01)00527-8. Accessed 2020") \
        == "10.1016/S0013-4686(01)00527-8"
    assert doi_in("doi: 10.1000/abc.def. Nature Commun. 3") == "10.1000/abc.def"
    assert doi_in("no identifier here") is None


def test_known_dois_include_joined_line_breaks() -> None:
    from paperaudit.synth.extras import known_dois, unknown_dois

    known = known_dois("see https://doi.org/10.1007/s10800-\n024-02177-x for details")
    assert "10.1007/s10800-024-02177-x" in known
    assert unknown_dois("Reference: 10.1007/s10800-024-02177-x.", known) == []
