from __future__ import annotations

from types import SimpleNamespace as NS

from paperaudit.detectors.identity import apply, facts


def loc(kind: str, label: str, caption: str) -> NS:
    return NS(kind=kind, label=label, page=1, caption=caption)


def test_facts():
    f = facts("Results for SiC/7075Al at 25 °C over 100 km of fibre, alloy 7075-T6 (2019)")
    assert f["distance"] == {"100 km"} and f["temperature"] == {"298 K"}
    assert {"SiC/7075Al", "7075-T6"} <= f["material"] and "2019" not in f["material"]


def test_caption_vs_citing_sentence_and_equal_data():
    located = [loc("figure", "3", "Fig. 3. Stability over 1600 km of fibre."),
               loc("figure", "7", "Fig. 7. Stability over 800 km of fibre."),
               loc("table", "2", "Table 2. Properties of alloy 5083.")]
    text = ("The link stability over 800 km is shown in Fig. 3 for all averaging times. "
            "Fig. 7 compares the 800 km and 1600 km links in detail. "
            "We list the properties of alloy 7075 in Table 2 for reference only.")
    located[0].caption = "Fig. 3. Stability. (a) 100 km; (b) 1600 km of fibre."
    got = apply("D", text, located, crosslinks=[("Fig. 3#b", "Fig. 7")])
    kinds = sorted((f.extra["type"], bool(f.extra.get("equal_data"))) for f in got)
    assert kinds == [("distance", False), ("distance", True), ("material", False)]


def test_sentence_starting_with_label_is_citing_and_grade_with_letter() -> None:
    located = [loc("figure", "S2", "Fig. S2 Flow curves of 5083 aluminum alloy at several rates.")]
    text = ("Fig. S2 shows the flow curves of solution-treated 5A06 aluminum alloy at several "
            "strain rates and temperatures.")
    out = apply("D", text, located)
    assert len(out) == 1 and out[0].extra["caption"] == ["5083"] and out[0].extra["text"] == ["5A06"]


def test_thousands_tolerance_and_comparatives() -> None:
    located = [loc("figure", "2", "Fig. 2. The 1600 km fibre spools in the laboratory.")]
    ok = "We built a 1,600.4 km fibre link from spools in the laboratory, shown in Fig. 2 here."
    assert apply("D", ok, located) == []
    comp = [loc("figure", "8", "Fig. 8. Maps of the alloy after the test (stroke: 5 mm).")]
    text = "As shown in Fig. 8, similar to the alloy at a stroke of 2 mm, the density stays high."
    assert apply("D", text, comp) == []
    assert facts("at 260 °C")["temperature"] == facts("at 533 K")["temperature"]


def test_case_main_pdf_prefers_non_supplementary(tmp_path) -> None:
    from paperaudit.case import main_pdf

    pdfs = [tmp_path / "x-SI.pdf", tmp_path / "x.pdf"]
    assert main_pdf(pdfs, {}) == pdfs[1]
    assert main_pdf([tmp_path / "a.pdf", tmp_path / "b.pdf"], {"si": ["a.pdf"]}).name == "b.pdf"


def test_year_like_alloy_grades() -> None:
    assert facts("measured on alloy 2024 plates")["material"] == {"2024"}
    assert facts("2024 aluminium plate")["material"] == {"2024"}
    assert facts("first published in 2024 by the group")["material"] == set()


def test_legend_against_caption():
    located = [loc("figure", "2", "Fig. 2. Tensile curves of alloy 6061-T6 at 300 K."),
               loc("figure", "4", "Fig. 4. Tensile curves of alloy 6061-T6 at 300 K.")]
    legends = {"Fig. 2": "6061-T6 300 K 400 K strain (%)",       # agrees with its caption
               "Fig. 4": "7075-T6 strain (%) 520 K"}               # names another alloy and T
    got = [f for f in apply("D", "", located, legends=legends) if f.extra.get("source")]
    assert sorted(f.extra["type"] for f in got) == ["material", "temperature"]
    assert all(f.severity.value == "minor" and "Fig. 4" in f.observed for f in got)


def test_caption_material_absent_from_methods_and_text():
    text = ("2. Materials and methods\nPlates of alloy 5083 were rolled and annealed.\n"
            "3. Results\nFig. 1 shows the grain size. Fig. 2 shows the hardness of alloy 5083.\n")
    located = [loc("figure", "1", "Fig. 1. Grain size of alloy 2219-T87 plates."),
               loc("figure", "2", "Fig. 2. Hardness of alloy 5083 plates.")]
    got = [f for f in apply("D", text, located) if f.extra.get("source") == "methods"]
    assert len(got) == 1 and got[0].extra["caption"] == ["2219-T87"]
    # no methods heading → not checked; the grade mentioned in the text → no finding
    assert not [f for f in apply("D", text.replace("2. Materials and methods", "Intro"),
                                 located) if f.extra.get("source")]
    told = text.replace("rolled", "rolled; a 2219-T87 plate served as reference,")
    assert not [f for f in apply("D", told, located) if f.extra.get("source")]


def test_ids_and_ticks_are_not_grades():
    f = facts("alloy plates, specimen 30725 and 0002, alloy 5083")
    assert f["material"] == {"5083"}


def test_legend_text_reads_words_inside_region_only():
    from paperaudit.detectors.identity import legend_text

    words = [NS(text="7075-T6", bbox=(50, 50, 80, 60)), NS(text="300", bbox=(90, 50, 100, 60)),
             NS(text="K", bbox=(101, 50, 105, 60)),
             NS(text="Fig.", bbox=(50, 210, 60, 220)),          # caption, excluded
             NS(text="outside", bbox=(300, 300, 340, 310))]
    doc = NS(words=lambda page: words)
    fig = NS(kind="figure", label="1", page=1, caption="Fig. 1. x", region=(40, 40, 200, 200),
             region_basis="graphics", caption_bbox=(40, 205, 200, 225))
    assert legend_text(doc, [fig]) == {"Fig. 1": "7075-T6 300 K"}
