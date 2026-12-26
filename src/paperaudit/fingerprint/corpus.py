"""Cross-document fingerprints over a hand-picked set of papers (tasks FP-01/02/03/06) and the
recurrence view (R dimension).

Every paper of the set is audited on its own (tables, curves, T0 detectors), then compared:

* **table rows** — identical informative numeric rows in two papers;
* **rare numbers** — numbers printed with ≥ 4 significant digits that two papers share (three or
  more shared, outside the rows already matched);
* **curves** — calibrated vector curves with the same points (same rule as dup.curves_intra).

Each cross-paper match is a ``data_reuse`` finding with the P questions answered as far as the
data allow: ``disclosed`` — the later paper's reference list cites the other one (DOI or title);
``identity_consistent`` — the row labels agree. ``PQuestions.classify`` then gives
legit_reuse / reporting_issue / P-candidate when both are known.

Recurrence: a table of open findings per paper and detector; a detector with hits in two or
more papers of the set is marked R. Nothing here judges intent.
"""

from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

from ..detectors.t0.dup_curves import (
    MATCH_FRACTION,
    MIN_POINTS,
    comparable,
    match_fraction,
    partial_match,
    scaled_copy,
)
from ..detectors.t0.dup_rows import informative
from ..extract.pdf import PdfDocument
from ..models import Anchor, Category, Finding, IntentTag, PQuestions, Severity
from ..pipeline import RunResult, run_pdf
from ..provenance.references import DOI_RE, parse_references
from ..review import adjudicate


def _clean(raw: str) -> str:
    return raw.replace("−", "-").replace(" ", "")


def _label(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", re.sub(r"\[[^\]]*\]", "", text.lower()))


# numbers that recur across unrelated papers for reasons that have nothing to do with reuse
COMMON = {"3.1416", "3.14159", "2.7183", "2.71828", "1.4142", "1.7321", "0.6931", "273.15",
          "298.15", "101.325", "6.626", "6.6261", "1.602", "1.6022", "1.381", "1.3806",
          "6.022", "6.0221", "8.854", "8.8542", "9.109", "299792458", "1.0545", "8.314",
          "8.3145", "9.8067", "96485", "0.0001", "0.001", "1000", "1024", "2048", "4096",
          "8192", "16384", "65536", "1550", "1310",
          # more constants, mantissas included (6.626e-34 is checked as 6.626)
          "3.142", "2.3026", "0.7071", "1.2566", "8.617", "8.6173", "6.582", "1.6726",
          "1.6605", "5.670", "5.6704", "2.898", "1.0974", "7.297", "5.292", "9.274", "2.998",
          "2.9979", "9.81", "9.807", "0.08206", "1.0546", "6.67430", "6.674", "4.135",
          "1.054", "3.0e8", "1.257",
          # laser and X-ray lines used as settings in many unrelated papers
          "632.8", "1064", "1053", "1030", "780", "850", "980", "355", "266", "405", "633",
          "1.5406", "0.15406", "1.54056", "0.154056", "1.5418", "0.15418", "1.7890",
          "0.7107", "0.07107"}
YEARISH = re.compile(r"^(19|20)\d\d$")


def common_number(raw: str) -> bool:
    """Physical/mathematical constants, powers of two, standard wavelengths, year-like integers
    and round settings: equal values in two papers are expected, not evidence of reuse."""
    c = _clean(raw).lstrip("+-")
    # a constant written in scientific notation: compare its mantissa
    mant = re.split(r"(?:[×x*·]10\^?|e)[-+−]?\d+$", c, flags=re.IGNORECASE)[0]
    if mant != c and mant in COMMON:
        return True
    # round settings (1500, 0.2500, 250.0): at most two significant digits once trailing
    # zeros are dropped — a chosen value, not a measurement that would coincide by chance
    core = re.sub(r"\D", "", c.lower().split("e")[0]).strip("0")
    return c in COMMON or bool(YEARISH.match(c)) or len(core) <= 2


def _sig(raw: str) -> int:
    return len(re.sub(r"\D", "", raw).lstrip("0"))


@dataclass
class Paper:
    name: str
    res: RunResult
    doi: str | None
    title: str
    refs_text: str
    rows: list[tuple[tuple[str, ...], str, str, int]] = field(default_factory=list)
    numbers: dict[str, list[tuple[str, int | None]]] = field(default_factory=dict)
    citing: dict[str, str] = field(default_factory=dict)  # "Fig. 3" → sentences citing it
    summary_text: str = ""   # abstract + conclusions: where a paper states its main results
    first_text: str = ""     # first page, for telling SI and versions of one work apart
    refs: dict[str, tuple[str | None, str]] = field(default_factory=dict)  # n → (doi, text)

    @property
    def doc_id(self) -> str:
        return self.res.doc_id

    def cites(self, other: Paper) -> bool:
        text = self.refs_text.lower()
        if other.doi and other.doi.lower() in text.replace(" ", ""):
            return True
        words = re.findall(r"[a-z]{5,}", other.title.lower())[:10]
        return len(words) >= 4 and sum(w in text for w in words) >= 0.8 * len(words)


def index_pdf(pdf: Path, out: Path, deep: bool = False, cache: bool = True) -> Paper:
    """Fingerprint one paper. ``deep`` also runs the single-paper detectors.

    The result is cached next to the paper's run (``fingerprint.pkl``) and reused when the PDF
    (sha256), the package version and the depth match, so a set can grow paper by paper and an
    interrupted run resumes. The cache is written by this tool for its own use only."""
    import hashlib
    import pickle

    from .. import __version__

    out = out.resolve()   # absolute: a cached fingerprint is reused from any working directory
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    cfile = out / pdf.stem / "fingerprint.pkl"
    if cache and cfile.exists():
        try:
            meta, paper = pickle.loads(cfile.read_bytes())
            if meta["sha"] == sha and meta["version"] == __version__ and (meta["deep"] or
                                                                          not deep):
                return paper
        except Exception:  # noqa: BLE001, S110 - a stale or broken cache is simply rebuilt
            pass
    paper = paper_from_result(pdf, run_pdf(pdf, out / pdf.stem, evidence=False,
                                           detectors=deep))
    if cache:
        try:
            cfile.write_bytes(pickle.dumps(({"sha": sha, "version": __version__, "deep": deep},
                                            paper)))
        except Exception:  # noqa: BLE001, S110 - caching is an optimisation only
            pass
    return paper


def paper_from_result(pdf: Path, res: RunResult) -> Paper:
    """Fingerprint of an already audited paper (rows, rare numbers, curves, references)."""
    with PdfDocument(pdf) as d:
        first = d.text(1)
    doi = next((m.group(0).rstrip(".,;)") for m in DOI_RE.finditer(first)), None)
    title = next((ln.strip() for ln in first.splitlines() if len(ln.strip()) > 20), pdf.stem)
    refs = parse_references(res.layout)
    p = Paper(pdf.stem, res, doi, title, " ".join(e.text for e in refs.entries.values()))
    p.first_text = first
    p.refs = {e.number: (e.doi, e.text) for e in refs.entries.values()}
    for t in res.tables:
        if t.status != "ok":
            continue
        for r in t.rows:
            raws = [_clean(c.raw) for c in r.cells[1:] if c.status == "ok" and c.value is not None]
            if informative(raws):
                p.rows.append((tuple(raws), t.id, r.key, t.pages[0]))
    if res.layout is not None:
        from ..detectors.identity import COMPARATIVE, _citing
        from ..pipeline import document_text

        full = document_text(res.layout)
        p.summary_text = summary_text(full)
        for key, sent in _citing(full):
            if not COMPARATIVE.search(sent):
                p.citing[key] = (p.citing.get(key, "") + " " + sent).strip()
    for v in res.values:
        if v.extraction_status == "ok" and _sig(v.raw) >= 4 and not common_number(v.raw):
            p.numbers.setdefault(_clean(v.raw), []).append((v.anchor.locator, v.anchor.page))
    return p


def identity_consistent(cap_a: str, cap_b: str) -> tuple[bool | None, dict[str, Any]]:
    """Compare the experimental identity two captions give (distance, temperature, material).
    False if some kind of fact is stated in both and shares nothing; True if at least one is
    stated in both and all agree; None if no kind of fact is stated in both."""
    from ..detectors.identity import _overlap, facts

    fa, fb = facts(cap_a or ""), facts(cap_b or "")
    verdict: bool | None = None
    detail: dict[str, Any] = {}
    for typ in ("distance", "temperature", "material"):
        if fa[typ] and fb[typ]:
            same = _overlap(fa[typ], fb[typ])
            detail[typ] = {"a": sorted(fa[typ]), "b": sorted(fb[typ]), "consistent": same}
            if not same:
                verdict = False
            elif verdict is None:
                verdict = True
    return verdict, detail


BACKGROUND = re.compile(r"\b(reported (in|by)|adapted from|reproduced (from|with)|taken from|"
                        r"from ref\.?|previous(ly)? (work|study|report)|our previous|"
                        r"as in \[|data from)\b|\[\d+(?:[,–-]\s*\d+)*\]", re.IGNORECASE)
INTRO = re.compile(r"\n\s*(?:1\.?\s*)?Introduction\b", re.IGNORECASE)
CONCL = re.compile(r"\n\s*(?:\d+\.?\s*)?Conclusions?\b", re.IGNORECASE)
REFS = re.compile(r"\n\s*References\b", re.IGNORECASE)


def summary_text(text: str) -> str:
    """Abstract (text before the Introduction heading, at most 3000 characters) plus the
    Conclusion(s) section up to the references. Empty when neither heading is found: then the
    'core' question stays unanswered instead of being guessed from arbitrary text."""
    m = INTRO.search(text)
    out = text[: m.start()][-3000:] if m else ""
    c = None
    for c in CONCL.finditer(text):
        pass
    if c is not None:
        r = REFS.search(text, c.end())
        out += "\n" + text[c.start(): r.start() if r else c.start() + 4000]
    return out


def role_and_core(p: Paper, item_id: str, values: tuple[str, ...] = ()
                  ) -> tuple[str, bool | None]:
    """P questions 3 and 4 for one side of a match, from the paper's own words.
    role: 'background' if the caption or a citing sentence marks the item as taken from
    elsewhere (a reference marker, "adapted from", "reported in", ...), else 'new_evidence'.
    core: the abstract or conclusion names the item or quotes one of its matched values."""
    key = re.split(r"[:/]", item_id)[0]
    said = _caption_of(p, item_id)
    role = "background" if BACKGROUND.search(said) else "new_evidence"
    summ = p.summary_text
    if not summ.strip():
        return role, None
    named = bool(re.search(re.escape(key).replace(r"\ ", r"\s*") + r"(?![\d])", summ))
    quoted = any(v and re.search(r"(?<![\d.])" + re.escape(v.lstrip("+-")) + r"(?![\d])", summ)
                 for v in values)
    return role, named or quoted


def _caption_of(p: Paper, item_id: str) -> str:
    """What the paper says about a table (``Table 2``) or about the figure a curve comes from
    (curve ids ``Fig. 3:p1:c0`` or ``Fig. 3/r0/s1``): its caption plus the non-comparative
    sentences that cite it."""
    caps = getattr(p.res, "captions", {}) or {}
    key = re.split(r"[:/]", item_id)[0]
    cap = next((t.caption for t in p.res.tables if t.id == item_id), None)
    if cap is None:
        cap = str(caps.get(key, ""))
    return f"{cap} {p.citing.get(key, '')}".strip()


def _finding(a: Paper, b: Paper, observed: str, anchors: list[Anchor],
             same_label: bool | None, kind: str,
             ids: tuple[str, str] | None = None, values: tuple[str, ...] = (),
             source: str | None = None) -> Finding:
    disclosed = a.cites(b) or b.cites(a) or bool(source)
    if source:
        same_label = True    # both name the same published result
    ident: dict[str, Any] = {}
    if ids is not None:
        cap_verdict, ident = identity_consistent(_caption_of(a, ids[0]), _caption_of(b, ids[1]))
        if cap_verdict is False:
            same_label = False          # the same data under a different stated identity
        elif same_label is None:
            same_label = cap_verdict
    role: str | None = None
    core: bool | None = None
    sides: dict[str, Any] = {}
    if ids is not None:
        ra, ca_ = role_and_core(a, ids[0], values)
        rb, cb_ = role_and_core(b, ids[1], values)
        sides = {a.name: {"role": ra, "core": ca_}, b.name: {"role": rb, "core": cb_}}
        # reuse is new evidence if either paper presents it as its own result
        role = "new_evidence" if "new_evidence" in (ra, rb) else "background"
        core = True if True in (ca_, cb_) else (False if (ca_, cb_) == (False, False) else None)
    pq = PQuestions(disclosed=disclosed, identity_consistent=same_label, role=role, core=core)
    cls = pq.classify()
    tags = [IntentTag.R] if cls in (None,) or cls.value.startswith("P") else []
    return Finding(
        finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=a.doc_id, category=Category.data_reuse,
        severity=Severity.major if cls and cls.value.startswith("P") else Severity.minor,
        detector=f"fingerprint.{kind}.v1", anchors=anchors, observed=observed,
        expected="different papers report different measurements unless the reuse is disclosed",
        p_questions=pq, intent_tags=tags,
        benign_explanations_tried=(["reuse disclosed by citation"] if disclosed else []),
        missing=["is it the same experiment (same sample, setting, date)?",
                 "is the earlier paper cited at this point?",
                 "do both papers copy the same baseline numbers from a third paper?"],
        extra={"papers": [a.name, b.name], "reuse_class": cls.value if cls else None,
               **({"identity": ident} if ident else {}),
               **({"role_core": sides} if sides else {}),
               **({"shared_source": source} if source else {})},
    )


MIN_IMAGE_AREA = 4000.0      # pt² (about 63 × 63 pt): smaller images are icons and marks
HEADER_BAND = 130.0          # pt from the top of page 1: journal logo and banner


def _images(p: Paper) -> list[tuple[str, int | None, str | None, int | None]]:
    """Experimental-looking images of a paper from its ledger: (id, page, sha, phash).

    Dropped as page furniture: chart-like/logo/decorative roles, tiny images, images in the
    first-page header band, and images repeated on two or more pages of the same paper."""
    import json as _json
    import sqlite3

    led = p.res.out_dir / "ledger.sqlite"
    if not led.exists():
        return []
    with sqlite3.connect(led) as c:
        rows = c.execute("SELECT id, page, sha256_pixels, phash, role, bbox_json FROM images"
                         ).fetchall()
    pages_of: dict[str, set[int]] = defaultdict(set)
    for r in rows:
        if r[2]:
            pages_of[r[2]].add(r[1] or 0)
    out = []
    for iid, page, sha, ph, role, bbox_json in rows:
        if (role or "") in ("chart_like", "logo", "decorative", "glyph", "strip", "overprint", "page_spill"):
            continue
        try:
            x0, y0, x1, y1 = (float(v) for v in _json.loads(bbox_json or "[]"))
        except (TypeError, ValueError):
            x0 = y0 = x1 = y1 = 0.0
        if (x1 - x0) * (y1 - y0) < MIN_IMAGE_AREA:
            continue
        if page == 1 and y1 <= HEADER_BAND:
            continue
        if sha and len(pages_of[sha]) >= 2:
            continue
        out.append((iid, page, sha, int(ph, 16) if ph else None))
    return out


def compare_images(a: Paper, b: Paper, max_bits: int = 6) -> list[Finding]:
    """FP-04: the same experimental image in two papers (pixel-identical or pHash ≤ 6 bits).
    Only within a chosen paper set — bulk image search across unrelated papers did not pay."""
    out = []
    for ia, pa, sa, ha in _images(a):
        for ib, pb, sb, hb in _images(b):
            exact = bool(sa and sa == sb)
            near = ha is not None and hb is not None and (ha ^ hb).bit_count() <= max_bits
            if exact or near:
                out.append(_finding(
                    a, b, f"{a.name} image {ia.split(':')[-1]} = {b.name} image "
                    f"{ib.split(':')[-1]} ({'identical pixels' if exact else 'perceptual hash'})",
                    [Anchor(doc_id=a.doc_id, page=pa, locator=f"image {ia}", verbatim=""),
                     Anchor(doc_id=b.doc_id, page=pb, locator=f"image {ib}", verbatim="")],
                    None, "image"))
                out[-1].extra.update({"sha_a": sa, "sha_b": sb})
    return out


SI_HEAD = re.compile(r"supporting\s+information|supplementa(ry|l)\s+(information|material|data)|"
                     r"electronic\s+supplementary", re.IGNORECASE)
SI_FILE = re.compile(r"(^|[^a-z])(si|esi|supp|suppl|supplement(ary)?|mmc\d*)([^a-z]|$)",
                     re.IGNORECASE)
STOPWORDS = {"with", "from", "that", "this", "their", "using", "based", "study", "analysis",
             "supporting", "information", "supplementary", "material", "for"}


def _title_words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", (t or "").lower()) if w not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def same_work(a: Paper, b: Paper) -> str | None:
    """Why two documents are one work (so their shared data is not cross-paper reuse):
    'supplementary' (one is the other's SI) or 'version' (preprint / published version with
    the same title). None if they are separate works. Deliberately strict: wrongly joining two
    papers would hide reuse between them."""
    for main, si in ((a, b), (b, a)):
        looks_si = bool(SI_FILE.search(si.name) or SI_HEAD.search(si.first_text[:800]))
        if not looks_si or SI_HEAD.search(main.first_text[:300]):
            continue
        stem = SI_FILE.sub(" ", si.name).strip(" -_").lower()
        if ((main.doi and main.doi.lower() in si.first_text.lower().replace(" ", ""))
                or stem == main.name.lower()
                or _jaccard(_title_words(main.title), _title_words(si.first_text[:600])) >= 0.6):
            return "supplementary"
    # versions: identical titles (every word, number and roman numeral counts, so
    # "Part I" and "Part II" of a series stay separate works and are compared)
    na, nb = _norm_title(a.title), _norm_title(b.title)
    doi_ok = (not a.doi or not b.doi or a.doi.lower() == b.doi.lower()
              or any(d.lower().startswith(PREPRINT_DOI) for d in (a.doi, b.doi)))
    if len(na.split()) >= 4 and na == nb and doi_ok:
        return "version"
    return None


# DOI prefixes of preprint servers (arXiv, bioRxiv/medRxiv, Research Square, SSRN, Preprints,
# ChemRxiv, TechRxiv, OSF): a preprint and its journal version have different DOIs
PREPRINT_DOI = ("10.48550/", "10.1101/", "10.21203/", "10.2139/", "10.20944/", "10.26434/",
                "10.36227/", "10.31219/", "10.31234/")


def _norm_title(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (t or "").lower()))


def families(papers: list[Paper]) -> list[tuple[list[str], str]]:
    """Groups of documents that are one work, with the reasons that joined them."""
    parent = {p.name: p.name for p in papers}
    why: dict[str, set[str]] = defaultdict(set)

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in combinations(papers, 2):
        r = same_work(a, b)
        if r:
            ra, rb = find(a.name), find(b.name)
            parent[rb] = ra
            why[ra] |= why.pop(rb, set()) | {r}
    groups: dict[str, list[str]] = defaultdict(list)
    for p in papers:
        groups[find(p.name)].append(p.name)
    return [(sorted(g), ", ".join(sorted(why[r]))) for r, g in groups.items() if len(g) > 1]


def compare(papers: list[Paper]) -> list[Finding]:
    out: list[Finding] = []
    fam = {n: i for i, (names, _) in enumerate(families(papers)) for n in names}
    # an image found in three or more papers of a set is publisher artwork, not data
    seen_in: dict[str, set[str]] = defaultdict(set)
    for p in papers:
        for _, _, sha, _ in _images(p):
            if sha:
                seen_in[sha].add(p.name)
    common = {sha for sha, names in seen_in.items() if len(names) >= 3}
    for a, b in combinations(papers, 2):
        if a.name in fam and fam.get(a.name) == fam.get(b.name):
            continue     # one work (main text + SI, or two versions): sharing data is expected
        out += [f for f in compare_images(a, b)
                if not ({f.extra.get("sha_a"), f.extra.get("sha_b")} & common)]
        matched_raws: set[str] = set()
        rows_b = defaultdict(list)
        for vec, tid, key, page in b.rows:
            rows_b[vec].append((tid, key, page))
        for vec, tid, key, page in a.rows:
            for tid_b, key_b, page_b in rows_b.get(vec, []):
                matched_raws.update(vec)
                out.append(_finding(
                    a, b, f"{a.name} {tid} row {key!r} = {b.name} {tid_b} row {key_b!r}: "
                    f"{' '.join(vec)}",
                    [Anchor(doc_id=a.doc_id, page=page, locator=f"{tid}, row {key!r}",
                            verbatim=key),
                     Anchor(doc_id=b.doc_id, page=page_b, locator=f"{tid_b}, row {key_b!r}",
                            verbatim=key_b)],
                    _label(key) == _label(key_b), "table_rows", ids=(tid, tid_b), values=vec,
                    source=shared_source(a, key, b, key_b)))
        out += partial_rows(a, b, matched_raws)
        shared = sorted(set(a.numbers) & set(b.numbers) - matched_raws)
        lam, p_chance = chance_of_shared(a.numbers, b.numbers, matched_raws, len(shared))
        if len(shared) >= 3 and p_chance < CHANCE_P:
            out.append(_finding(
                a, b, f"{a.name} and {b.name} share {len(shared)} numbers printed with ≥4 "
                f"significant digits: {', '.join(shared[:12])} (about {lam:.2g} expected by "
                f"chance for numbers of these formats; probability of {len(shared)} or more "
                f"by chance {p_chance:.1g})",
                [Anchor(doc_id=a.doc_id, locator=a.numbers[shared[0]][0][0],
                        page=a.numbers[shared[0]][0][1], verbatim=shared[0]),
                 Anchor(doc_id=b.doc_id, locator=b.numbers[shared[0]][0][0],
                        page=b.numbers[shared[0]][0][1], verbatim=shared[0])],
                None, "rare_numbers"))
        for ca in [c for fc in a.res.figures for c in fc.curves]:
            for cb in [c for fc in b.res.figures for c in fc.curves]:
                if not (comparable_curve(ca) and comparable_curve(cb)):
                    continue
                if not comparable(ca, cb):
                    # a record moved in time or level no longer overlaps the original
                    shifted = _shifted_copy(ca, cb)
                    if shifted is not None:
                        out.append(_finding(
                            a, b, f"{a.name} {ca.id} and {b.name} {cb.id}: {shifted}",
                            [Anchor(doc_id=a.doc_id, page=ca.page, locator=ca.id, verbatim=""),
                             Anchor(doc_id=b.doc_id, page=cb.page, locator=cb.id, verbatim="")],
                            None, "curves", ids=(ca.id, cb.id)))
                    continue
                hit, n = match_fraction(ca, cb)
                how = "coincide"
                if not (hit >= MIN_POINTS and hit >= MATCH_FRACTION * n):
                    # separately drawn/digitised figures: equal up to a calibration offset, or
                    # a subset of the points taken from the other paper's curve
                    pm = partial_match(ca, cb)
                    if pm is None:
                        sc = scaled_copy(ca, cb)
                        if sc is not None:
                            # one noisy dataset rescaled (k ≠ 1) or offset: another unit or
                            # normalisation is the benign reading, so P decides the class
                            out.append(_finding(
                                a, b, f"{a.name} {ca.id} and {b.name} {cb.id}: one curve is "
                                f"{sc['k']:.4g}·(the other) + {sc['c']:.4g} at all {sc['n']} "
                                f"shared x positions (max residual {sc['max_resid']:.2g}, "
                                "within plotting resolution) although both are noisy",
                                [Anchor(doc_id=a.doc_id, page=ca.page, locator=ca.id,
                                        verbatim=""),
                                 Anchor(doc_id=b.doc_id, page=cb.page, locator=cb.id,
                                        verbatim="")],
                                None, "curves", ids=(ca.id, cb.id)))
                            continue
                        shifted = _shifted_copy(ca, cb)
                        if shifted is not None:
                            out.append(_finding(
                                a, b, f"{a.name} {ca.id} and {b.name} {cb.id}: {shifted}",
                                [Anchor(doc_id=a.doc_id, page=ca.page, locator=ca.id,
                                        verbatim=""),
                                 Anchor(doc_id=b.doc_id, page=cb.page, locator=cb.id,
                                        verbatim="")],
                                None, "curves", ids=(ca.id, cb.id)))
                        continue
                    hit, n = pm["matched"], pm["n"]
                    how = (f"coincide after a common offset of {pm['offset']:.3g} "
                           f"(at x = {', '.join(f'{x:.3g}' for x in pm['x'])})")
                if hit >= MIN_POINTS or (how != "coincide" and hit >= 4):
                    out.append(_finding(
                        a, b, f"{a.name} {ca.id} and {b.name} {cb.id}: {hit} of {n} points "
                        f"{how}",
                        [Anchor(doc_id=a.doc_id, page=ca.page, locator=ca.id, verbatim=""),
                         Anchor(doc_id=b.doc_id, page=cb.page, locator=cb.id, verbatim="")],
                        None, "curves", ids=(ca.id, cb.id)))
    return adjudicate(out)


def recurrence(papers: list[Paper]) -> tuple[dict[str, dict[str, int]], list[str]]:
    table: dict[str, dict[str, int]] = {}
    for p in papers:
        counts: dict[str, int] = defaultdict(int)
        for f in p.res.open_findings:
            counts[f.detector] += 1
        table[p.name] = dict(counts)
    detectors = sorted({d for c in table.values() for d in c})
    recurring = [d for d in detectors if sum(1 for c in table.values() if c.get(d)) >= 2]
    return table, recurring


def control_section(case: Path, papers: list[Paper], deep: list[Paper]) -> list[str]:
    """X5: open findings in the seed author's papers vs the senior author's control papers.
    Negative (clean) control results are reported as such."""
    cfile = case / "investigate" / "candidates.yaml"
    if not cfile.exists():
        return []
    import yaml

    data = yaml.safe_load(cfile.read_text("utf-8")) or {}
    controls = {str(c.get("doi")).lower() for c in data.get("candidates", [])
                if c.get("relation") == "pi_control" and c.get("selected")}
    if not controls:
        return []
    rows = []
    for p in deep:
        is_ctrl = bool(p.doi and p.doi.lower() in controls) or any(
            d.split("/")[-1] in p.name.lower() for d in controls)
        rows.append((p.name, "control (senior author, no seed first author)" if is_ctrl
                     else "seed lineage", len(p.res.open_findings)))
    L = ["", "## Individual vs group (X5)", "", "| paper | group | open findings |",
         "|---|---|---:|"]
    L += [f"| {n} | {g} | {k} |" for n, g, k in rows]
    L += ["", ("Control papers with no open findings are a negative result and stay in the "
               "report. Papers are matched to controls by their first-page DOI (or a DOI suffix "
               "in the file name).")]
    return L


CITE = re.compile(r"\[(\d+(?:\s*[,–-]\s*\d+)*)\]")


def _cited(p: Paper, label: str) -> list[tuple[str | None, str]]:
    """References a row label cites ("ResNet-50 [12]", "[3, 5]", "[7–9]")."""
    nums: list[int] = []
    for m in CITE.finditer(label or ""):
        for lo, hi, one in re.findall(r"(\d+)\s*[–-]\s*(\d+)|(\d+)", m.group(1)):
            if one:
                nums.append(int(one))
            elif int(hi) >= int(lo):
                nums += list(range(int(lo), min(int(hi), int(lo) + 20) + 1))
    return [p.refs[str(n)] for n in nums if str(n) in p.refs]


def shared_source(a: Paper, key_a: str, b: Paper, key_b: str) -> str | None:
    """Both rows cite the same third work (same DOI, or ≥ 70 % of title/author words): two
    papers copying one published baseline, which is disclosed reuse, not reuse between them."""
    for da, ta in _cited(a, key_a):
        for db, tb in _cited(b, key_b):
            if da and db and da.lower() == db.lower():
                return da
            if _jaccard(_title_words(ta), _title_words(tb)) >= 0.7:
                return " ".join(ta.split()[:10])
    return None


def partial_rows(a: Paper, b: Paper, matched: set[str]) -> list[Finding]:
    """FP-03 partial matches: rows sharing ≥3 informative values in any column order, covering
    ≥ 3/4 of the shorter row (columns reordered, a value edited, a column dropped). Exact row
    matches are found before and their values are skipped here."""
    import math
    from collections import Counter

    from ..detectors.t0.dup_rows import informative

    index: dict[str, list[int]] = defaultdict(list)
    for j, (vec, *_rest) in enumerate(b.rows):
        for v in set(vec):
            index[v].append(j)
    found: list[Finding] = []
    seen: set[tuple[int, int]] = set()
    for i, (va, tid, key, page) in enumerate(a.rows):
        cand = Counter(j for v in set(va) for j in index.get(v, []))
        for j in cand:
            vb, tid_b, key_b, page_b = b.rows[j]
            if va == vb or (i, j) in seen:
                continue
            common = list((Counter(va) & Counter(vb)).elements())
            need = max(3, math.ceil(0.75 * min(len(va), len(vb))))
            if len(common) < need or not informative(common) or set(common) <= matched:
                continue
            seen.add((i, j))
            how = ("same values, columns reordered" if sorted(va) == sorted(vb)
                   else f"{len(common)} of {max(len(va), len(vb))} values shared")
            found.append(_finding(
                a, b, f"{a.name} {tid} row {key!r} ≈ {b.name} {tid_b} row {key_b!r}: {how} "
                f"({' '.join(sorted(common))})",
                [Anchor(doc_id=a.doc_id, page=page, locator=f"{tid}, row {key!r}", verbatim=key),
                 Anchor(doc_id=b.doc_id, page=page_b, locator=f"{tid_b}, row {key_b!r}",
                        verbatim=key_b)],
                _label(key) == _label(key_b), "table_rows_partial", ids=(tid, tid_b),
                values=tuple(common), source=shared_source(a, key, b, key_b)))
            matched.update(common)
    return found


CHANCE_P = 1e-4


def _format(raw: str) -> tuple[int, int, bool]:
    c = _clean(raw)
    neg = c.startswith("-")
    c = c.lstrip("+-")
    whole, _, frac = c.partition(".")
    return len(whole.lstrip("0") or "0"), len(frac), neg


def _space(fmt: tuple[int, int, bool]) -> float:
    """How many distinct numbers share this printed format (e.g. dd.dd → 9000)."""
    whole, frac, _ = fmt
    if whole == 1 and frac:
        return 10.0 ** (whole + frac)            # 0.xxxx … 9.xxxx
    return 9 * 10.0 ** (whole - 1 + frac)


def chance_of_shared(na: dict[str, Any], nb: dict[str, Any], skip: set[str],
                     k: int) -> tuple[float, float]:
    """Expected number of exact coincidences between two papers' numbers, format by format
    (Σ n_a·n_b / space), and the Poisson probability of k or more by chance. Papers with
    hundreds of percentages share several two-decimal values by chance alone."""
    import math

    ca: dict[tuple[int, int, bool], int] = defaultdict(int)
    cb: dict[tuple[int, int, bool], int] = defaultdict(int)
    for raw in na:
        if raw not in skip:
            ca[_format(raw)] += 1
    for raw in nb:
        if raw not in skip:
            cb[_format(raw)] += 1
    lam = sum(n * cb[f] / _space(f) for f, n in ca.items() if f in cb)
    if k <= 0:
        return lam, 1.0
    term = math.exp(-lam)
    below = 0.0
    for i in range(k):
        below += term
        term *= lam / (i + 1)
    return lam, max(0.0, 1.0 - below)


def _shifted_copy(ca: Any, cb: Any) -> str | None:
    """T1-02 across papers: one dense record shifted in x and level (same rule as within a paper:
    detrended residuals correlate ≥ 0.9 on every fixed window, shuffled control < 0.3)."""
    from ..analysis.series import shift_match

    if ca.kind == "markers" or cb.kind == "markers" or min(len(ca.points), len(cb.points)) < 50:
        return None
    if getattr(ca, "x_scale", None) != getattr(cb, "x_scale", None) or \
            getattr(ca, "y_scale", None) != getattr(cb, "y_scale", None):
        return None
    xa = [p[0] for p in ca.points]
    xb = [p[0] for p in cb.points]
    sa, sb = max(xa) - min(xa), max(xb) - min(xb)
    if min(sa, sb) <= 0 or max(sa, sb) / min(sa, sb) > 2:
        return None          # different time bases: not one record
    pre = min(xa) - min(xb)  # align the starts first, then search around that
    r = shift_match(ca.points, [(x + pre, y) for x, y in cb.points], steps=201)
    if r is None or r.overlap < 40:
        return None
    worst = min(r.residual_corr.values())
    shuffled = abs(r.controls.get("shuffled_residual_corr", 1.0))
    if worst < 0.9 or shuffled >= 0.3:
        return None
    return (f"one record shifted by {pre + r.shift:.4g} in x and {r.offset:.4g} in y: detrended "
            "residuals correlate " + ", ".join(f"{v:.2f} (window {w})"
                                               for w, v in r.residual_corr.items())
            + f" over {r.overlap} points; shuffled control {shuffled:.2f}")


def comparable_curve(c: Any) -> bool:
    """Curves the cross-paper comparison actually uses: calibrated lines/markers with at least
    MIN_POINTS points (bars and very short series coincide by chance too easily)."""
    return bool(c.status == "ok" and c.points and c.kind in ("line", "markers")
                and len(c.points) >= MIN_POINTS)


CLASS_ORDER = ["P-strong", "P-candidate", "reporting_issue", None, "legit_reuse"]
CLASS_MEANING = {
    "P-strong": "same data under another stated identity, presented as new and on a main result",
    "P-candidate": "same data under another stated identity (or label); needs a person to check",
    "reporting_issue": "same data and identity, but the reuse is not disclosed",
    None: "the four questions could not all be answered from the papers",
    "legit_reuse": "disclosed reuse of the same experiment (citation or a shared cited source)",
}


def _yn(v: Any) -> str:
    return "—" if v is None else ("yes" if v is True else "no" if v is False else str(v))


def match_sections(findings: list[Finding]) -> list[str]:
    """Cross-paper matches grouped by reuse class, most serious first, each with the four
    P answers and the evidence behind the identity answer."""
    L: list[str] = []
    by: dict[Any, list[Finding]] = defaultdict(list)
    for f in findings:
        by[f.extra.get("reuse_class")].append(f)
    for cls in CLASS_ORDER:
        group = by.get(cls, [])
        if not group:
            continue
        L += ["", f"### {cls or 'undetermined'} ({len(group)})", "", f"_{CLASS_MEANING[cls]}_",
              "", "| match | disclosed | same identity | role | main result | evidence |",
              "|---|---|---|---|---|---|"]
        for f in group:
            pq = f.p_questions
            ev = []
            for typ, d in (f.extra.get("identity") or {}).items():
                ev.append(f"{typ}: {', '.join(d['a'])} vs {', '.join(d['b'])}")
            if f.extra.get("shared_source"):
                ev.append(f"both cite: {f.extra['shared_source']}")
            obs = f.observed.replace("|", "/")
            L.append(f"| [{f.severity.value}] {obs[:220]} | {_yn(pq.disclosed if pq else None)} | "
                     f"{_yn(pq.identity_consistent if pq else None)} | "
                     f"{_yn(pq.role if pq else None)} | {_yn(pq.core if pq else None)} | "
                     f"{'; '.join(ev).replace('|', '/') or '—'} |")
    return L


def coverage(papers: list[Paper]) -> list[dict[str, Any]]:
    """What each paper contributed to the comparison (FP coverage, reported with every set run)."""
    out = []
    for p in papers:
        calibrated = [c for fc in p.res.figures for c in fc.curves
                      if getattr(c, "points", None) and getattr(c, "status", "ok") == "ok"]
        out.append({"paper": p.name, "rows": len(p.rows), "numbers": len(p.numbers),
                    "curves": sum(comparable_curve(c) for c in calibrated),
                    "curves_excluded": len(calibrated) - sum(comparable_curve(c)
                                                             for c in calibrated),
                    "images": len(_images(p))})
    return out


def _stop(out: Path) -> list[str] | None:
    """INV-05 stop rules for an expansion, now that this run recorded each paper's outcome;
    None when the set did not come from an expansion."""
    edges = out.parent.parent / "investigate" / "expansion_edge.jsonl"
    if not edges.exists():
        return None
    from ..synth.extras import stop_reasons

    return stop_reasons(edges, outcomes_path=out / "agent" / "outcomes.json")


def idle_section(run_dirs: list[Path]) -> list[str]:
    """Checks that could not run on any audited paper: their silence says nothing."""
    from ..eval.costs import collect

    stats = collect([d for d in run_dirs if (d / "logs" / "audit_run.jsonl").exists()])
    idle = sorted(det for det, s in stats.items()
                  if s.get("runs", 0) and s.get("not_run", 0) == s.get("runs", 0))
    if not idle:
        return []
    return ["", "## Checks that ran on no paper", "",
            ("These detectors' prerequisites were missing in every audited paper, so they "
             "tested nothing here; no finding from them is not evidence of a clean set: "
             + ", ".join(f"`{d}`" for d in idle) + ".")]


def run_set(pdfs: list[Path], out: Path, seed: Path | None = None,
            deep_all: bool = True, budget: int = 5, screen_step: Any = None,
            deep_step: Any = None, refuter: Any = None,
            agent_family: str | None = None, library: Path | None = None) -> dict[str, Any]:
    """Compare a paper set and investigate it in two tiers (HANDOVER.md section 2.1).

    Tier 1 on every paper: fingerprints, the single-paper baseline detectors, and an agent
    screen when a screening agent is available. Escalation rules then choose the papers for a
    deep agent investigation (``budget`` of them). ``deep_all=False`` restores the old
    behaviour of running the baseline only on the seed and on papers with a match.
    ``library``: a library index (FP-01); each paper is also looked up among papers audited
    before, and the set's papers are added to it afterwards."""
    out.mkdir(parents=True, exist_ok=True)
    papers = [index_pdf(p, out / "papers", deep=deep_all) for p in pdfs]
    findings = compare(papers)
    lib_findings: list[Finding] = []
    lib_size: int | None = None
    if library is not None:
        from .library import add, lookup, open_library, size

        conn = open_library(library)
        lib_size = size(conn)
        mine = {p.doc_id for p in papers}
        for p in papers:
            lib_findings += lookup(conn, p, exclude=mine)
        for p in papers:
            add(conn, p)
        conn.close()
        (out / "library_matches.json").write_text(
            json.dumps([f.model_dump(mode="json") for f in lib_findings], indent=1), "utf-8")
    hit = {an.doc_id for f in findings for an in f.anchors}
    deep = [i for i, p in enumerate(papers)
            if deep_all or p.doc_id in hit or (seed is not None and pdfs[i] == seed)]
    for i in deep:
        papers[i] = index_pdf(pdfs[i], out / "papers", deep=True)
    skipped = [p.name for i, p in enumerate(papers) if i not in deep]
    from ..agent.group import load_meta
    from ..agent.orchestrate import investigate_set, plan_section, summary_section

    inv = investigate_set(papers, [f.model_dump(mode="json") for f in findings], out,
                          seed=next((papers[i].name for i, q in enumerate(pdfs) if q == seed),
                                    None), budget=budget, screen_step=screen_step,
                          deep_step=deep_step, meta=load_meta(out.parent.parent, papers),
                          refuter=refuter, agent_family=agent_family)
    table, recurring = recurrence([papers[i] for i in deep])
    (out / "findings.json").write_text(
        json.dumps([f.model_dump(mode="json") for f in findings], indent=1), "utf-8")
    detectors = sorted({d for c in table.values() for d in c})
    cov = coverage(papers)
    L = ["# Paper set: cross-document comparison", "",
         (f"{len(papers)} papers. Matches are candidates; reuse disclosed by citation and "
          "consistent labels is legitimate."), "",
         *summary_section(inv, [f.model_dump(mode="json") for f in findings], _stop(out)),
         "## What was compared", "",
         (f"{len(papers) * (len(papers) - 1) // 2} paper pairs. A paper with nothing in a "
          "column could not be compared on that kind of evidence (no match there means "
          "*not tested*)."),
         "", "| paper | table rows | rare numbers | curves compared (excluded) | images |",
         "|---|---|---|---|---|"]
    L += [f"| {c['paper']} | {c['rows']} | {c['numbers']} | {c['curves']} "
          f"({c['curves_excluded']}) | {c['images']} |" for c in cov]
    L += ["", ("Excluded curves: bar charts and series with fewer than "
               f"{MIN_POINTS} points (too short to tell reuse from coincidence).")]
    fams = families(papers)
    if fams:
        L += ["", "Treated as one work and not compared with each other (their shared data is "
              "expected): " + "; ".join(f"{' + '.join(n)} ({r})" for n, r in fams) + "."]
    L += ["", "## Cross-paper matches", ""]
    if not findings:
        L.append("None at the tested scope (table rows, rare numbers, calibrated curves).")
    L += match_sections(findings)
    if lib_size is not None:
        L += ["", "## Library matches (papers audited before, outside this set)", "",
              (f"Library: {lib_size} papers before this run (table rows and rare numbers "
               "only). A match is a lead: add the named paper to the set for a full "
               "comparison.") if lib_size else "Library was empty before this run.", ""]
        L += ([f"- {f.observed}" for f in lib_findings] if lib_findings else
              (["None at the tested scope (table rows, rare numbers)."] if lib_size else []))
    L += control_section(out.parent.parent, papers, [papers[i] for i in deep])
    L += plan_section(inv)
    L += ["", "## Baseline audits", "",
          ("Every paper (tier 1)." if deep_all else
           f"Seed and papers with a cross-paper match: {len(deep)}. Fingerprint only, no "
           f"trigger: {', '.join(skipped) if skipped else 'none'}."),
          "", "## Recurrence (open findings per deep-audited paper and detector)", ""]
    if detectors:
        L.append("| paper | " + " | ".join(f"`{d.split('.v')[0]}`" for d in detectors) + " |")
        L.append("|---|" + "---:|" * len(detectors))
        for name, counts in table.items():
            L.append(f"| {name} | " + " | ".join(str(counts.get(d, 0)) for d in detectors)
                     + " |")
        L += ["", ("Detectors with hits in ≥2 papers (R): "
                   f"{', '.join(recurring) if recurring else 'none'}")]
    else:
        L.append("No open findings in any paper.")
    L += idle_section([out / "papers" / papers[i].name for i in deep])
    L += ["", "Per-paper reports: " + ", ".join(f"`papers/{p.name}/report/REPORT.md`"
                                               for p in papers), ""]
    (out / "CORPUS.md").write_text("\n".join(L), "utf-8")
    from ..agent.orchestrate import report_json

    (out / "CORPUS.json").write_text(json.dumps(
        report_json(inv, [f.model_dump(mode="json") for f in findings]), indent=1,
        ensure_ascii=False, default=str), "utf-8")
    return {"papers": [p.name for p in papers], "coverage": cov,
            "deep": [papers[i].name for i in deep],
            "fingerprint_only": skipped, "matches": len(findings),
            "recurring": recurring, "report": str(out / "CORPUS.md"),
            "plan": [{"paper": d.paper, "status": d.status, "reasons": d.reasons}
                     for d in inv["decisions"]]}
