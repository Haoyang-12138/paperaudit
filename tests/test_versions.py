from __future__ import annotations

import json

from paperaudit.acquire.metadata import parse_crossref
from paperaudit.eval.costs import collect, table


def test_relations_and_costs(tmp_path):
    w = parse_crossref({"DOI": "10.5555/x", "title": ["T"], "relation": {
        "has-preprint": [{"id-type": "doi", "id": "10.5555/pre"}]}})
    assert w.relations == [{"type": "has-preprint", "doi": "10.5555/pre"}]
    d = tmp_path / "run"
    (d / "logs").mkdir(parents=True)
    (d / "logs" / "audit_run.jsonl").write_text(json.dumps(
        {"detector_id": "x.v1", "result": "ran", "n_tested": 5, "n_candidates": 1,
         "duration_ms": 20}) + "\n")
    (d / "findings.json").write_text(json.dumps({"findings": [
        {"detector": "x.v1", "human_review": {"decision": "confirmed"}}]}))
    s = collect([d])
    assert s["x.v1"]["runs"] == 1 and s["x.v1"]["review_confirmed"] == 1
    assert "| x.v1 | 1 |" in table(s)


def test_identity_and_diff(tmp_path):
    import pytest

    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    from paperaudit.acquire.versions import check_identity, diff_versions

    def write(path, body):
        with PdfPages(path) as pp:
            fig = plt.figure(figsize=(8.5, 11))
            fig.text(0.1, 0.9, "Stable transfer of optical frequency over fibre links")
            fig.text(0.1, 0.85, "https://doi.org/10.5555/abc.123")
            fig.text(0.1, 0.8, body)
            pp.savefig(fig)
            plt.close(fig)

    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    write(a, "The instability reaches 3.21 at 100 s and 4.56 at 1000 s.")
    write(b, "The instability reaches 3.21 at 100 s and 4.65 at 1000 s.")
    assert check_identity(a, "10.5555/abc.123", None).ok
    assert not check_identity(a, "10.5555/other.9", None).ok
    d = diff_versions(a, b)
    assert [x["raw"] for x in d["only_a"]] == ["4.56"] and [x["raw"] for x in d["only_b"]] == ["4.65"]


def test_preprint_fetched_and_diffed(tmp_path):
    import pytest

    mpl = pytest.importorskip("matplotlib")
    mpl.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    from paperaudit.acquire.http import HttpClient
    from paperaudit.acquire.versions import fetch_preprint, preprint_dois, write_version_diff

    def write(path, body):
        with PdfPages(path) as pp:
            fig = plt.figure(figsize=(8.5, 11))
            fig.text(0.1, 0.8, body)
            pp.savefig(fig)
            plt.close(fig)

    main, pre_src = tmp_path / "main.pdf", tmp_path / "pre_src.pdf"
    write(main, "The gain reaches 12.34 dB at 1550 nm.")
    write(pre_src, "The gain reaches 11.02 dB at 1550 nm.")

    class Routes:
        def get(self, url, headers):
            if "arxiv.org/pdf/2101.00001" in url:
                return 200, pre_src.read_bytes(), {}
            return 404, b"{}", {}

    w = parse_crossref({"DOI": "10.5555/x", "title": ["T"], "relation": {
        "has-preprint": [{"id-type": "doi", "id": "10.48550/arXiv.2101.00001"}]}})
    assert preprint_dois(w) == ["10.48550/arxiv.2101.00001"]
    http = HttpClient(tmp_path / "cache", mode="online", transport=Routes())
    path, note = fetch_preprint(w, http, None, tmp_path / "versions")
    assert path is not None and "via arxiv" in note
    got = write_version_diff(tmp_path / "version_diff.md", main, path, "arXiv")
    assert got["only_published"] == 1 and got["only_preprint"] == 1
    text = (tmp_path / "version_diff.md").read_text()
    assert "`12.34`" in text and "`11.02`" in text
    none = parse_crossref({"DOI": "10.5555/y", "title": ["T"]})
    assert fetch_preprint(none, http, None, tmp_path / "v2") == (
        None, "no preprint relation at Crossref")
