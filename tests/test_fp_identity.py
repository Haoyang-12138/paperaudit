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
    a = NS(kind="line", points=base, x_scale="linear", y_scale="linear")
    b = NS(kind="line", points=shifted, x_scale="linear", y_scale="linear")
    assert _shifted_copy(a, b) is not None
    # relabelled to start much later: no overlap with the original time axis at all
    late = NS(kind="line", points=[(x + 500.0, y - 2.0) for x, y in base[10:]],
              x_scale="linear", y_scale="linear")
    assert _shifted_copy(a, late) is not None
    c = NS(kind="line", points=_series(2), x_scale="linear", y_scale="linear")
    assert _shifted_copy(a, c) is None
    # same values on a ten times longer time base are not one record
    slow = NS(kind="line", points=[(x * 10, y) for x, y in base], x_scale="linear",
              y_scale="linear")
    assert _shifted_copy(a, slow) is None
    assert _shifted_copy(NS(kind="markers", points=base, x_scale="linear",
                            y_scale="linear"), b) is None


def _paper_ns(captions: dict[str, str], citing: dict[str, str]):
    from paperaudit.fingerprint.corpus import Paper

    res = NS(out_dir=None, doc_id="d", figures=[], tables=[], values=[], captions=captions,
             layout=None)
    p = Paper("p", res, None, "p", "")  # type: ignore[arg-type]
    p.citing = citing
    return p


def test_identity_from_caption_and_citing_sentences_for_both_curve_id_styles() -> None:
    from paperaudit.fingerprint.corpus import _caption_of

    a = _paper_ns({"Fig. 3": "Fig. 3. Stability of the link."},
                  {"Fig. 3": "Fig. 3 shows the laboratory link over 60 km of spooled fibre."})
    b = _paper_ns({"Fig. 2": "Fig. 2. Stability of the field link."},
                  {"Fig. 2": "Fig. 2 shows the deployed link over 450 km of field fibre."})
    ca, cb = _caption_of(a, "Fig. 3/r0/s1"), _caption_of(b, "Fig. 2:p0:c1")
    assert "60 km" in ca and "450 km" in cb
    assert identity_consistent(ca, cb)[0] is False
    assert _caption_of(a, "Fig. 9/r0/s0") == ""


def test_comparable_curves() -> None:
    from paperaudit.fingerprint.corpus import comparable_curve

    pts = [(float(i), float(i)) for i in range(6)]
    assert comparable_curve(NS(status="ok", points=pts, kind="line"))
    assert not comparable_curve(NS(status="ok", points=pts, kind="bars"))
    assert not comparable_curve(NS(status="ok", points=pts[:3], kind="markers"))
    assert not comparable_curve(NS(status="uncalibrated", points=pts, kind="line"))


TEXT = ("A synthetic study.\nAbstract. We reach a saving of -104.552 % on set C.\n"
        "1. Introduction\nBody text. Table 1 lists results.\n"
        "5. Conclusions\nTable 1 shows the best saving overall.\nReferences\n[1] X.")


def test_summary_and_role_core() -> None:
    from paperaudit.fingerprint.corpus import role_and_core, summary_text

    summ = summary_text(TEXT)
    assert "-104.552" in summ and "best saving" in summ and "Body text" not in summ
    assert summary_text("No headings at all. Table 1 shows -104.552.") == ""
    p = _paper_ns({}, {"Table 1": "Table 1 lists results measured here."})
    p.res.tables = [NS(id="Table 1", caption="Table 1. Savings on alloy 5083.")]
    p.summary_text = summ
    assert role_and_core(p, "Table 1", ("-104.552",)) == ("new_evidence", True)
    p.citing = {"Table 1": "Table 1 reproduces the values reported in [4]."}
    assert role_and_core(p, "Table 1")[0] == "background"
    p.summary_text = ""
    assert role_and_core(p, "Table 1")[1] is None


def test_p_strong_needs_identity_role_and_core() -> None:
    from paperaudit.fingerprint.corpus import _finding, summary_text

    def side(name: str, cap: str, summ: str):
        p = _paper_ns({}, {})
        p.name = name
        p.res.tables = [NS(id="Table 1", caption=cap)]
        p.summary_text = summ
        return p

    a = side("a", "Table 1. Savings on alloy 5083.", "")
    b = side("b", "Table 1. Savings on alloy 6061.", summary_text(TEXT))
    f = _finding(a, b, "o", [], True, "table_rows", ids=("Table 1", "Table 1"),
                 values=("-104.552",))
    assert f.extra["reuse_class"] == "P-strong" and f.severity.value == "major"
    b.summary_text = ""
    f = _finding(a, b, "o", [], True, "table_rows", ids=("Table 1", "Table 1"))
    assert f.extra["reuse_class"] == "P-candidate"


def test_chance_of_shared_numbers() -> None:
    from paperaudit.fingerprint.corpus import chance_of_shared

    # hundreds of two-decimal percentages: several coincidences are expected
    a = {f"{50 + i * 0.07:.2f}": 1 for i in range(500)}
    b = {f"{50 + i * 0.11:.2f}": 1 for i in range(100)}
    lam, p = chance_of_shared(a, b, set(), 8)
    assert lam > 2 and p > 1e-3
    # a few shared values with four decimals between small papers are not chance
    few = {f"{i}.{1000 + 37 * i}": 1 for i in range(1, 6)}
    lam, p = chance_of_shared(few, few, set(), 5)
    assert lam < 0.01 and p < 1e-9


def test_same_work_is_strict() -> None:
    from paperaudit.fingerprint.corpus import same_work

    def doc(name: str, title: str, doi: str | None, first: str = ""):
        p = _paper_ns({}, {})
        p.name, p.title, p.doi, p.first_text = name, title, doi, first or title
        return p

    main = doc("x", "Stable transfer of microwave signals over fibre links", "10.5555/x")
    si = doc("x-SI", "Supporting Information", None,
             "Supporting Information for: Stable transfer of microwave signals over fibre "
             "links. doi:10.5555/x")
    assert same_work(main, si) == "supplementary"
    pre = doc("pre", main.title, "10.48550/arXiv.0001")
    assert same_work(main, pre) == "version"
    # Part I / Part II of a series, and same title with two journal DOIs: separate works
    p1 = doc("p1", "Synthetic transfer study part I", "10.5555/p1")
    p2 = doc("p2", "Synthetic transfer study part II", "10.5555/p2")
    assert same_work(p1, p2) is None
    twin = doc("twin", main.title, "10.5555/other")
    assert same_work(main, twin) is None


def test_partial_rows() -> None:
    from paperaudit.fingerprint.corpus import partial_rows

    def p(name: str, rows):
        q = _paper_ns({}, {})
        q.name = name
        q.rows = [(tuple(v), "Table 1", k, 1) for k, v in rows]
        return q

    row = ["-31.427", "-44.183", "-52.906", "-61.204", "-70.338"]
    a = p("a", [("Ours", row)])
    edited = p("b", [("Variant", [row[0], row[1], "-53.117", row[3], row[4]])])
    f = partial_rows(a, edited, set())
    assert len(f) == 1 and "4 of 5 values shared" in f[0].observed
    assert f[0].extra["reuse_class"] == "P-candidate"
    swapped = p("c", [("Variant", [row[4], row[0], row[3], row[1], row[2]])])
    assert "columns reordered" in partial_rows(a, swapped, set())[0].observed
    # three shared values out of five is not three quarters of the row
    some = p("d", [("Other", [row[0], row[1], row[2], "-12.004", "-13.551"])])
    assert partial_rows(a, some, set()) == []


def test_shared_source() -> None:
    from paperaudit.fingerprint.corpus import shared_source

    def p(refs):
        q = _paper_ns({}, {})
        q.refs = refs
        return q

    third = (None, "C. Third, A published synthetic baseline method, J. Synth. 2020.")
    a = p({"3": third, "1": (None, "Z. Synth, Filler synthetic work one, J. Synth. 2018.")})
    b = p({"1": third})
    assert shared_source(a, "Method Z [3]", b, "Method Z [1]")
    assert shared_source(a, "Method Z [1]", b, "Method Z [1]") is None   # different works
    assert shared_source(a, "Method Z", b, "Method Z [1]") is None       # one side uncited
    c = p({"4": ("10.5555/third", "anything")})
    d = p({"9": ("10.5555/THIRD", "something else")})
    assert shared_source(c, "M [4]", d, "M [9]") == "10.5555/third"


def test_fingerprint_cache(tmp_path, monkeypatch) -> None:
    from pathlib import Path

    import pytest

    pytest.importorskip("reportlab")
    pytest.importorskip("pdfplumber")
    from paperaudit.eval.inject import _write_pdf
    from paperaudit.eval.set_inject import FILLER_REFS, _paper
    from paperaudit.fingerprint import corpus

    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, _paper("Cache study title here", "10.5555/c", "alloy 5083",
                           [("Ours", ["-31.427", "-44.183", "-52.906"])], FILLER_REFS))
    monkeypatch.chdir(tmp_path)
    first = corpus.index_pdf(pdf, Path("out"))            # a relative folder, as from the CLI
    assert first.res.out_dir.is_absolute()
    calls = []
    monkeypatch.setattr(corpus, "run_pdf", lambda *a, **k: calls.append(1))
    monkeypatch.chdir("/")
    again = corpus.index_pdf(pdf, tmp_path / "out")
    assert calls == [] and again.rows == first.rows           # served from the cache
    with pytest.raises(AttributeError):                        # deep needs a fresh run
        corpus.index_pdf(pdf, tmp_path / "out", deep=True)
    assert calls == [1]


def test_round_settings_are_common_but_measurements_are_not() -> None:
    for raw in ("1500", "0.2500", "250.0", "−3500", "1.5e3", "12000"):
        assert common_number(raw), raw
    for raw in ("1523", "0.2513", "251.7", "1.503", "3.141", "120.5"):
        assert not common_number(raw), raw
