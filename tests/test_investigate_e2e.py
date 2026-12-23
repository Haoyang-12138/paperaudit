"""End to end through the human gates: seed paper → authors (confirmed by a person) →
candidate works (selected by a person) → open copies fetched → paper set → P verdict.

Every network call goes to a fake transport serving synthetic Crossref and Unpaywall records
and synthetic PDFs (10.5555 is a test prefix; no real work is involved)."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from paperaudit.acquire.http import HttpClient
from paperaudit.eval.inject import _write_pdf
from paperaudit.eval.set_inject import FILLER_REFS, _paper
from paperaudit.fingerprint.corpus import run_set
from paperaudit.investigate.expand import (
    fetch_selected,
    seed_work,
    write_authors,
    write_candidates,
)

ORCID = "0000-0002-1825-0097"
SEED, REUSE, OTHER = "10.5555/e2e.seed", "10.5555/e2e.reuse", "10.5555/e2e.other"
ROW = ["-31.427", "-44.183", "-52.906"]


def _work(doi: str, title: str) -> dict:
    return {"DOI": doi, "title": [title], "type": "journal-article",
            "issued": {"date-parts": [[2025]]},
            "author": [{"given": "Ada", "family": "Synth", "ORCID": f"https://orcid.org/{ORCID}",
                        "affiliation": [{"name": "Synthetic Lab"}]},
                       {"given": "Bo", "family": "Example"}]}


class Fake:
    def __init__(self, pdfs: dict[str, bytes]) -> None:
        self.pdfs = pdfs
        self.urls: list[str] = []

    def get(self, url: str, headers: dict[str, str]) -> tuple[int, bytes, dict[str, str]]:
        self.urls.append(url)
        u = unquote(url)
        if "api.crossref.org/works?" in u and f"orcid:{ORCID}" in u:
            items = [_work(SEED, "Seed study"), _work(REUSE, "Seed study follow-up on plates"),
                     _work(OTHER, "Unrelated synthetic study")]
            return 200, json.dumps({"message": {"items": items}}).encode(), {}
        for doi, title in ((SEED, "Seed study"),):
            if f"api.crossref.org/works/{doi}" in u.split("?")[0]:
                return 200, json.dumps({"message": _work(doi, title)}).encode(), {}
        if "api.unpaywall.org/v2/" in u:
            doi = u.split("/v2/")[1].split("?")[0]
            body = {"best_oa_location": {"url_for_pdf": f"https://files.example.org/{doi}.pdf"}}
            return 200, json.dumps(body).encode(), {}
        if u.startswith("https://files.example.org/"):
            doi = u.split("files.example.org/")[1][:-4]
            return 200, self.pdfs[doi], {}
        return 404, b"", {}


def test_seed_to_p_verdict(tmp_path: Path) -> None:
    case = tmp_path / "case"
    (case / "sources").mkdir(parents=True)
    _write_pdf(case / "sources" / "seed.pdf", _paper(
        "Seed study", SEED, "alloy 5083", [("Baseline", ["-10.112", "-12.407", "-15.993"]),
                                           ("Proposed", ROW)], FILLER_REFS))
    pdfs: dict[str, bytes] = {}
    for doi, material, rows in (
            (REUSE, "alloy 6061", [("Baseline", ["-9.875", "-11.002", "-14.106"]),
                                   ("Proposed", ROW)]),
            (OTHER, "alloy 7075", [("Baseline", ["-8.104", "-9.551", "-12.730"]),
                                   ("Proposed", ["-21.338", "-25.017", "-30.442"])])):
        p = tmp_path / f"{doi.rsplit('.', 1)[1]}.pdf"
        _write_pdf(p, _paper(f"Study {doi}", doi, material, rows, FILLER_REFS))
        pdfs[doi] = p.read_bytes()
    fake = Fake(pdfs)
    http = HttpClient(tmp_path / "cache", mode="online", transport=fake,
                      mailto="test@example.org")

    seed = seed_work(SEED, http)
    authors_file = write_authors(case, seed)
    # gate 1: without a confirmed author nothing is expanded
    with pytest.raises(ValueError, match="no confirmed authors"):
        write_candidates(case, seed, http, reason="test: manual trigger")
    data = yaml.safe_load(authors_file.read_text("utf-8"))
    data["authors"][0]["confirmed"] = True
    authors_file.write_text(yaml.safe_dump(data), "utf-8")

    cands = write_candidates(case, seed, http, reason="test: manual trigger")
    assert {c.doi for c in cands} == {REUSE, OTHER}          # the seed itself is left out
    # gate 2: only selected works are fetched
    cfile = case / "investigate" / "candidates.yaml"
    cdata = yaml.safe_load(cfile.read_text("utf-8"))
    for c in cdata["candidates"]:
        c["selected"] = True
    cfile.write_text(yaml.safe_dump(cdata), "utf-8")
    got = fetch_selected(case, http, "test@example.org")
    assert sorted(got["fetched"]) == [OTHER, REUSE] and got["missing"] == []
    edges = [json.loads(x) for x in (case / "investigate" / "expansion_edge.jsonl")
             .read_text("utf-8").splitlines()]
    assert all(e["approved_by_human"] for e in edges) and len(edges) == 2

    corpus = sorted((case / "corpus").glob("*.pdf"))
    seed_pdf = case / "sources" / "seed.pdf"
    run_set([seed_pdf, *corpus], case / "work" / "set", seed=seed_pdf)
    findings = json.loads((case / "work" / "set" / "findings.json").read_text("utf-8"))
    rows = [f for f in findings if f["detector"] == "fingerprint.table_rows.v1"]
    assert len(rows) == 1                                   # only the reusing paper matches
    assert rows[0]["extra"]["reuse_class"] == "P-candidate"
    assert rows[0]["extra"]["identity"]["material"]["consistent"] is False
    corpus_md = (case / "work" / "set" / "CORPUS.md").read_text("utf-8")
    assert "What was compared" in corpus_md
