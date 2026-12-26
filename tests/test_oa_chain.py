"""Open-access chain (ACQ-02): Unpaywall → arXiv → Europe PMC → publisher (Crossref, CC licence).
All responses are SYNTHETIC; their structure follows the public API documentation."""
from __future__ import annotations

import json
from pathlib import Path

from paperaudit.acquire.http import HttpClient
from paperaudit.acquire.oa import fetch_reference
from paperaudit.provenance.references import RefEntry

DOI = "10.5555/synthetic.oa"
PDF = b"%PDF-1.4 synthetic"


class Routes:
    """URL substring → (status, body bytes); the first matching route answers."""

    def __init__(self, routes: list[tuple[str, int, bytes]]):
        self.routes, self.urls = routes, []

    def get(self, url, headers):
        self.urls.append(url)
        for key, status, body in self.routes:
            if key in url:
                return status, body, {}
        return 404, b"{}", {}


def j(x) -> bytes:
    return json.dumps(x).encode()


ATOM = (f"<feed><entry><id>http://arxiv.org/abs/2101.01234v2</id>"
        f"<arxiv:doi xmlns:arxiv='http://arxiv.org/schemas/atom'>{DOI}</arxiv:doi>"
        f"</entry></feed>").encode()
EPMC = {"resultList": {"result": [{"doi": DOI, "fullTextUrlList": {"fullTextUrl": [
    {"availabilityCode": "S", "documentStyle": "pdf", "url": "https://example.org/sub.pdf"},
    {"availabilityCode": "OA", "documentStyle": "pdf", "url": "https://example.org/epmc.pdf"}]}}]}}
CR = {"message": {"DOI": DOI, "license": [{"URL": "https://creativecommons.org/licenses/by/4.0/"}],
                  "link": [{"URL": "https://example.org/pub.pdf",
                            "content-type": "application/pdf"}]}}


def fetch(tmp_path: Path, routes, email=None, text="A. Author, A synthetic paper (2020).",
          doi: str | None = DOI):
    t = Routes(routes)
    http = HttpClient(tmp_path / "cache", mode="online", transport=t)
    return fetch_reference(RefEntry("3", text, doi), http, email, tmp_path / "out"), t


def test_arxiv_by_doi_when_unpaywall_has_none(tmp_path: Path) -> None:
    f, _ = fetch(tmp_path, [("unpaywall", 200, j({"best_oa_location": None})),
                            ("export.arxiv.org", 200, ATOM),
                            ("arxiv.org/pdf/2101.01234", 200, PDF)], email="x@example.org")
    assert f.status == "fetched" and f.reason == "via arxiv"
    assert f.source_url == "https://arxiv.org/pdf/2101.01234" and f.path.read_bytes() == PDF


def test_arxiv_id_printed_in_reference_needs_no_doi(tmp_path: Path) -> None:
    f, t = fetch(tmp_path, [("arxiv.org/pdf/2203.04567", 200, PDF)],
                 text="B. Author, preprint arXiv:2203.04567v3 (2022).", doi=None)
    assert f.status == "fetched" and not any("export.arxiv.org" in u for u in t.urls)


def test_europepmc_only_open_access_pdf(tmp_path: Path) -> None:
    f, _ = fetch(tmp_path, [("export.arxiv.org", 200, b"<feed></feed>"),
                            ("europepmc", 200, j(EPMC)),
                            ("example.org/epmc.pdf", 200, PDF)])
    assert f.status == "fetched" and f.source_url == "https://example.org/epmc.pdf"
    assert f.reason == "via europepmc"


def test_publisher_pdf_only_with_cc_licence(tmp_path: Path) -> None:
    routes = [("export.arxiv.org", 200, b"<feed></feed>"),
              ("europepmc", 200, j({"resultList": {"result": []}})),
              ("api.crossref.org", 200, j(CR)), ("example.org/pub.pdf", 200, PDF)]
    f, _ = fetch(tmp_path, routes)
    assert f.status == "fetched" and f.reason == "via publisher"
    closed = {"message": {**CR["message"], "license": [{"URL": "https://example.org/tdm"}]}}
    routes[2] = ("api.crossref.org", 200, j(closed))
    f, _ = fetch(tmp_path / "b", routes)
    assert f.status == "not_open_access"
    assert "publisher: no CC-licensed PDF link" in f.reason and "arxiv: no arXiv" in f.reason


def test_arxiv_search_hit_with_another_doi_is_not_taken(tmp_path: Path) -> None:
    other = ATOM.replace(DOI.encode(), b"10.5555/another")
    f, _ = fetch(tmp_path, [("export.arxiv.org", 200, other),
                            ("arxiv.org/pdf/", 200, PDF)])
    assert f.status == "not_open_access"
