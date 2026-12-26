"""Open-access full text (task ACQ-02) and the needs list (task ACQ-06).

Only legal open copies are fetched, from these sources in order, each one's outcome recorded:

1. Unpaywall's best OA location (needs a contact e-mail, PAPERAUDIT_MAILTO);
2. arXiv — an arXiv identifier printed in the reference, else the arXiv API searched by DOI;
3. Europe PMC — a full-text link the API marks open access (availability code ``OA``) in PDF;
4. the publisher, through Crossref — a PDF link deposited with a Creative Commons licence.

Anything else is written to ``needs.md`` for the user to place in ``inbox/``; files there are
matched to references by DOI or title words found on their first page. Paywalls are never
bypassed: a link is followed only when its source states the copy is open.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..extract.pdf import PdfDocument
from ..provenance.references import DOI_RE, RefEntry
from .http import HttpClient, HttpError, NotRecorded
from .metadata import normalize_doi


@dataclass
class Fetch:
    ref: str
    doi: str | None
    status: str                 # fetched | inbox | not_open_access | no_doi | failed
    path: Path | None = None
    source_url: str | None = None
    reason: str = ""


def oa_pdf_url(doi: str, http: HttpClient, email: str) -> str | None:
    data = http.get_json(f"https://api.unpaywall.org/v2/{normalize_doi(doi)}", {"email": email})
    if not data:
        return None
    loc = data.get("best_oa_location") or {}
    url = loc.get("url_for_pdf")
    return str(url) if url else None


ARXIV_ID = re.compile(r"arXiv[:\s]*(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?",
                      re.IGNORECASE)
ARXIV_API = "https://export.arxiv.org/api/query"
EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
CROSSREF_WORKS = "https://api.crossref.org/works/"


def arxiv_pdf_url(ref: RefEntry, http: HttpClient) -> str | None:
    """arXiv identifier printed in the reference, else the arXiv API searched by DOI."""
    m = ARXIV_ID.search(ref.text or "")
    if m:
        return f"https://arxiv.org/pdf/{m.group(1)}"
    if not ref.doi:
        return None
    r = http.get(ARXIV_API, {"search_query": f'doi:"{normalize_doi(ref.doi)}"',
                             "max_results": "1"})
    if r.status != 200:
        return None
    feed = r.body.decode("utf-8", "replace")
    ids = re.findall(r"<id>\s*https?://arxiv\.org/abs/([^<\s]+?)\s*</id>", feed)
    if not ids:
        return None
    entry_doi = re.search(r"<arxiv:doi[^>]*>\s*([^<\s]+)\s*</arxiv:doi>", feed)
    if not entry_doi or normalize_doi(entry_doi.group(1)) != normalize_doi(ref.doi):
        return None          # a search hit without the same DOI is not this paper
    aid = re.sub(r"v\d+$", "", ids[0])
    return f"https://arxiv.org/pdf/{aid}"


def europepmc_pdf_url(doi: str, http: HttpClient) -> str | None:
    """A PDF full-text link Europe PMC marks open access (availability code OA)."""
    data = http.get_json(EUROPEPMC, {"query": f'DOI:"{normalize_doi(doi)}"', "format": "json",
                                     "resultType": "core"})
    for res in ((data or {}).get("resultList") or {}).get("result") or []:
        if normalize_doi(res.get("doi") or "") != normalize_doi(doi):
            continue
        for u in ((res.get("fullTextUrlList") or {}).get("fullTextUrl") or []):
            if u.get("availabilityCode") == "OA" and u.get("documentStyle") == "pdf" \
                    and u.get("url"):
                return str(u["url"])
    return None


def publisher_oa_pdf_url(doi: str, http: HttpClient) -> str | None:
    """A PDF link the publisher deposited at Crossref under a Creative Commons licence."""
    data = http.get_json(CROSSREF_WORKS + normalize_doi(doi))
    msg = (data or {}).get("message") or {}
    licences = [str(x.get("URL", "")) for x in msg.get("license") or []]
    if not any("creativecommons.org" in u for u in licences):
        return None
    for link in msg.get("link") or []:
        if link.get("content-type") == "application/pdf" and link.get("URL"):
            return str(link["URL"])
    return None


def fetch_reference(ref: RefEntry, http: HttpClient | None, email: str | None,
                    dest: Path) -> Fetch:
    if http is None:
        return Fetch(ref.number, ref.doi, "failed", reason="offline (no HTTP client)")
    if not ref.doi and not ARXIV_ID.search(ref.text or ""):
        return Fetch(ref.number, None, "no_doi", reason="no DOI or arXiv id in the reference")
    tried: list[str] = []
    errors = False
    sources = [
        ("unpaywall", lambda: oa_pdf_url(ref.doi, http, email) if ref.doi and email else None,
         "no contact e-mail (PAPERAUDIT_MAILTO)" if not email else "no open copy listed"),
        ("arxiv", lambda: arxiv_pdf_url(ref, http), "no arXiv version"),
        ("europepmc", lambda: europepmc_pdf_url(ref.doi, http) if ref.doi else None,
         "no open PDF"),
        ("publisher", lambda: publisher_oa_pdf_url(ref.doi, http) if ref.doi else None,
         "no CC-licensed PDF link at Crossref"),
    ]
    for name, find, none_reason in sources:
        try:
            url = find()
        except (HttpError, NotRecorded, ValueError) as e:
            tried.append(f"{name}: {str(e)[:80]}")
            errors = True
            continue
        if not url:
            tried.append(f"{name}: {none_reason}")
            continue
        try:
            r = http.get(url)
        except (HttpError, NotRecorded) as e:
            tried.append(f"{name}: {str(e)[:80]}")
            errors = True
            continue
        if r.status != 200 or not r.body.startswith(b"%PDF"):
            tried.append(f"{name}: open copy is not a PDF")
            continue
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / f"ref{ref.number}.pdf"
        path.write_bytes(r.body)
        return Fetch(ref.number, ref.doi, "fetched", path, url, reason=f"via {name}")
    return Fetch(ref.number, ref.doi, "failed" if errors else "not_open_access",
                 reason="; ".join(tried))


def first_page_text(pdf: Path) -> str:
    try:
        with PdfDocument(pdf) as d:
            return d.text(1)
    except Exception:  # noqa: BLE001 - unreadable file: no match
        return ""


def match_inbox(refs: dict[str, RefEntry], inbox: list[Path]) -> dict[str, Path]:
    """Reference number → PDF in the inbox, by DOI on the first page, else by title words."""
    out: dict[str, Path] = {}
    for pdf in inbox:
        text = first_page_text(pdf)
        flat = re.sub(r"\s+", " ", text).lower()
        dois = {normalize_doi(m.group(0).rstrip(".,;)")) for m in DOI_RE.finditer(text)}
        for num, e in refs.items():
            if num in out:
                continue
            if e.doi and normalize_doi(e.doi) in dois:
                out[num] = pdf
                break
            words = [w for w in re.findall(r"[a-z]{5,}", e.text.lower())][:12]
            if len(words) >= 6 and sum(w in flat for w in words) >= 0.8 * len(words):
                out[num] = pdf
                break
    return out


def write_needs(path: Path, wanted: list[tuple[RefEntry, str, Fetch]]) -> None:
    lines = ["# Files needed for this case", "",
             ("The papers below are cited for baseline numbers but no open copy could be "
              "obtained. Put the PDFs in `inbox/` (any file name) and run the case again."), "",
             "| ref | why | DOI | status | reference |", "|---|---|---|---|---|"]
    for ref, why, f in wanted:
        if f.status in ("fetched", "inbox"):
            continue
        lines.append(f"| [{ref.number}] | {why} | {ref.doi or '—'} | {f.status}: {f.reason} | "
                     f"{ref.first_words}… |")
    path.write_text("\n".join(lines) + "\n", "utf-8")
