"""Evidence check for issues an agent reports (AGT-02).

An agent may investigate freely, but what it reports is only kept if the evidence holds:

* every quote must be found in the paper (on the stated page when one is given);
* every cited tool result must exist in this investigation's log and be about a paper of the
  issue; results that only show what was read (a page, a table) are *access* and support a
  lead at most, results that compare something (a value or curve found in two papers) are
  *support*;
* every number check's printed value must be the paper's own (a ledger value whose raw text
  equals it, or the number verbatim in the text): the agent cannot supply it. The check is
  recomputed from the ledger by code; a check whose recomputed value
  agrees with the printed value within its printed precision does not support an issue and is
  dropped (the model's own arithmetic is never used);
* no misconduct language: an issue that calls something fraud or fabrication is rejected —
  that judgement belongs to a person;
* severity is the agent's proposal capped by the evidence: quotes or access only → minor; a
  verified number mismatch or a supporting comparison → major; never critical. Whether the
  agent's formula is the scientifically right one is not verified and is noted for review.

An issue with no verified evidence left is rejected, and the reasons are returned.
"""

from __future__ import annotations

import re
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from ..llm.tasks import quote_in
from ..models import Anchor, Category, Finding, Severity, Status
from ..synth.extras import ACCUSATORY
from .tools import Toolbox

DETECTOR = "agent.investigate.v1"
ORDER = [Severity.info, Severity.minor, Severity.major, Severity.critical]
VERDICT = re.compile(
    r"\b(probability|likelihood|chance) (of|that) (fraud|fabricat|misconduct)\w*"
    r"|\b\d{1,3}(\.\d+)?\s*%\s*(likely|certain|sure)\b"
    r"|\b\d{1,3}(\.\d+)?\s*%\s*(probability|chance) (that|it|this|the data)"
    r"|\b(invented|made[- ]up|faked?|doctored|cooked) (data|results?|values?|numbers?|figures?)"
    r"|\b(deliberately|intentionally|knowingly) (altered|changed|reused|copied|misreport)",
    re.IGNORECASE)


class Quote(BaseModel):
    paper: str
    page: int | None = None
    text: str


class NumberCheck(BaseModel):
    """'The printed value ``stated`` should equal ``expr`` over these ledger values.'"""

    paper: str
    expr: str
    inputs: dict[str, str]            # name → value id
    stated: str                       # the number as printed in the paper
    stated_value_id: str | None = None


class AgentIssue(BaseModel):
    paper: str
    title: str
    claim: str
    category: Category = Category.other
    quotes: list[Quote] = Field(default_factory=list)
    tool_results: list[str] = Field(default_factory=list)
    numbers: list[NumberCheck] = Field(default_factory=list)
    proposed_severity: Severity = Severity.minor
    benign_explanations_considered: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)


def _half_unit(raw: str) -> Decimal:
    """Half a unit in the last printed place, for plain and scientific notation
    (``1.2e-3`` → 0.00005, ``12.50E+2`` → 0.5)."""
    s = raw.strip().replace("−", "-").replace(",", "").lstrip("+-")
    mant, _, exp = s.lower().partition("e")
    decimals = len(mant.split(".", 1)[1]) if "." in mant else 0
    return Decimal(1).scaleb(-decimals + (int(exp) if exp else 0)) / 2


# a complete numeric token: sign, digits (thousands separators allowed), decimals, exponent
NUM_TOKEN = re.compile(r"(?<![\w.])[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
                       r"(?:[eE][-+−]?\d+)?(?![\w.]\d)(?!\.\d)")


def _canon(tok: str) -> str:
    """Canonical text of a numeric token: unicode minus → '-', no thousands separators,
    leading '+' dropped. Precision and sign are kept, so '5.00' ≠ '-5.00' ≠ '5'."""
    return tok.strip().replace("−", "-").replace(",", "").lstrip("+")


def numeric_tokens(text: str) -> list[tuple[str, int, int]]:
    """Every complete numeric token in ``text`` with its character span."""
    return [(m.group(0), m.start(), m.end()) for m in NUM_TOKEN.finditer(text)]


# tool results that compare or constrain something; the rest show access (what was read)
def supports(r: dict[str, Any]) -> bool:
    res = r["result"]
    if r["tool"] == "search_value":
        return False   # an equal number elsewhere is an exploratory match, not evidence of reuse
    if r["tool"] == "search_curve":
        return bool(res.get("hits"))
    if r["tool"] == "fit":
        return False   # a lead: the model and the independence of its inputs are claims
    if r["tool"] == "compare_values":
        return False   # a lead: independence and comparability are claims, not computations
    if r["tool"] == "get_identity":
        return False   # a statement of identity; a conflict needs both sides (record_identity)
    return False


def _norm_num(raw: str) -> str:
    return raw.strip().replace("−", "-").replace(",", "").lstrip("+")


_COMMA_NEIGHBOUR = re.compile(r"\d,\d")

# what a printed number asserts: an equality, a bound, an approximation, a value with an
# uncertainty. Only equalities and one-sided bounds can be checked by recomputation.
_SYM = {"<": "lt", "≤": "le", "⩽": "le", "<=": "le", ">": "gt", "≥": "ge", "⩾": "ge",
        ">=": "ge", "~": "approx", "∼": "approx", "≈": "approx", "≲": "approx", "≳": "approx"}
# negated comparatives first: "not less than" is ≥, "no more than" is ≤
_NEGATED = [(re.compile(r"\b(not|no)\s+(less|lower|smaller|fewer)\s+than\s*$", re.IGNORECASE), "ge"),
            (re.compile(r"\b(not|no)\s+(more|greater|higher|larger)\s+than\s*$", re.IGNORECASE), "le"),
            (re.compile(r"\bnot\s+(below|under)\s*$", re.IGNORECASE), "ge"),
            (re.compile(r"\bnot\s+(above|over|exceed\w*)\s*$", re.IGNORECASE), "le")]
_WORDS = [(re.compile(r"\b(less than|lower than|smaller than|below|under)\s*$", re.IGNORECASE), "lt"),
          (re.compile(r"\b(up to|at most|not more than|no more than|maximum of|max\.?)\s*$",
                      re.IGNORECASE), "le"),
          (re.compile(r"\b(more than|greater than|higher than|larger than|above|over|"
                      r"exceed(?:s|ing)?)\s*$", re.IGNORECASE), "gt"),
          (re.compile(r"\b(at least|not less than|no less than|minimum of|min\.?)\s*$",
                      re.IGNORECASE), "ge"),
          (re.compile(r"\b(about|approximately|approx\.?|around|roughly|nearly|almost|"
                      r"circa|ca\.)\s*$", re.IGNORECASE), "approx")]


def qualifier_of(before: str, after: str = "") -> str | None:
    """The qualifier a number is printed with, from the text right before it ('< ', '≤',
    'less than', 'about') or after it ('± 0.05', '(5)' uncertainty): lt/le/gt/ge, approx,
    pm (uncertainty), or None for a plain equality."""
    b = before.rstrip()
    for sym in ("<=", ">=", *sorted(k for k in _SYM if len(k) == 1)):
        if b.endswith(sym):
            return _SYM[sym]
    for pat, q in _NEGATED:
        if pat.search(b[-40:]):
            return q
    tail = b[-40:]
    for pat, q in _WORDS:
        m = pat.search(tail)
        if m:
            # any other negated phrase ("not at most", "never above") is not interpreted:
            # the relation is unknown, which can only be a lead
            if re.search(r"\b(not|no|never)\s+$", tail[: m.start()]):
                return "approx"
            return q
    # an uncertainty after the number: "± 0.05", "+/- 0.05", "(50)" (in units of the last
    # digits), also after a unit ("1.00 V ± 0.05 V")
    if re.match(r"\s*(±|\+/-|\+-)", after) or re.match(r"\(\d+\)", after) or \
            re.match(r"\s*[A-Za-zµμΩ°%/·]{1,6}\s*(±|\+/-)", after):
        return "pm"
    return None


def _cell_qualifier(raw: str) -> str | None:
    s = raw.strip()
    m = re.match(r"^([<>≤≥⩽⩾~∼≈≲≳]=?)", s)
    if m:
        return _SYM.get(m.group(1), _SYM.get(m.group(1)[0]))
    if "±" in s or "+/-" in s or re.search(r"\d\(\d+\)$", s):
        return "pm"
    return None


def text_numbers(flat: str, with_qualifier: bool = False
                 ) -> list[tuple[str, Decimal, Decimal, int, int]]:
    """Complete numbers in text, read by the same parser as the extractor (so ``10^-13`` is one
    number, 1e-13, not the tokens 10 and -13): (printed text, value, half a unit in the last
    printed place, start, end). A number touching a comma between digits (``3,14``: a decimal
    comma or a list?) is ambiguous and left out; it can only be cited through a ledger cell."""
    from ..extract.numparse import find_numbers

    out = []
    for pn in find_numbers(flat):
        if pn.value is None or pn.start is None or pn.end is None or pn.status != "ok":
            continue
        body = pn.raw
        if pn.unit and body.endswith(pn.unit):
            body = body[: -len(pn.unit)].rstrip()
        a, b = pn.start, pn.start + len(body)
        if _COMMA_NEIGHBOUR.search(flat[max(0, a - 2): a + 1]) or \
                _COMMA_NEIGHBOUR.search(flat[b - 1: b + 2]):
            continue
        iv = pn.interval()
        half = (iv[1] - iv[0]) / 2 if iv else Decimal(0)
        out.append((body, pn.value, half, a, b))
    return out


def text_qualifier(flat: str, a: int, b: int) -> str | None:
    return qualifier_of(flat[max(0, a - 40): a], flat[b: b + 16])


def printed_quantity(tb: Any, n: NumberCheck
                     ) -> tuple[str | None, Decimal | None, Decimal, str]:
    raw, value, half, _q, where = printed_quantity_q(tb, n)
    return raw, value, half, where


def printed_quantity_q(tb: Any, n: NumberCheck
                       ) -> tuple[str | None, Decimal | None, Decimal, str | None, str]:
    """As ``printed_quantity``, with the qualifier the number is printed with (see
    ``qualifier_of``) before ``where``."""
    """The value the paper actually prints, never the agent's copy of it: (printed text, value,
    half a unit in its last place, where) or (None, None, 0, why).

    With ``stated_value_id`` the ledger cell must exist, be confirmed (status ok), not be an
    operand, and its raw text or parsed value must equal ``stated``; value and precision are
    the ledger's parsed reading. Without it, ``stated`` must be a complete number of the
    paper's text as the extractor reads it (not a fragment of a longer or scientific form)."""
    if n.stated_value_id:
        if n.stated_value_id in n.inputs.values():
            return None, None, Decimal(0), None, "the printed value cannot also be an operand"
        try:
            raw, value, half, status = tb.quantity(n.paper, n.stated_value_id)
        except (KeyError, ValueError) as e:
            return None, None, Decimal(0), None, f"stated_value_id: {e}"
        if status != "ok":
            return None, None, Decimal(0), None, (
                f"the cell {n.stated_value_id} was read with status {status!r}: its value is "
                "not confirmed, so it cannot be a strong mismatch")
        try:
            same = Decimal(_norm_num(n.stated)) == value or raw.strip() == n.stated.strip()
        except ArithmeticError:
            same = raw.strip() == n.stated.strip()
        if not same:
            return None, None, Decimal(0), None, (f"the paper prints {raw!r} (read as {value}) at "
                                            f"{n.stated_value_id}, not {n.stated!r}")
        return raw, value, half, _cell_qualifier(raw), n.stated_value_id
    flat = re.sub(r"\s+", " ", tb.full_text(n.paper))
    want = _canon(n.stated)
    for body, value, half, a, b in text_numbers(flat):
        # the whole number, with its sign, precision and exponent
        if _canon(body) == want or body.replace(" ", "") == n.stated.replace(" ", ""):
            return (body, value, half, text_qualifier(flat, a, b),
                    f"text: …{flat[max(0, a - 60): b + 20]}…")
    return None, None, Decimal(0), None, (
        f"{n.stated!r} is not printed as a complete number in {n.paper} (a part of a longer "
        "or scientific number, an ambiguous comma form, or a number without its sign, does "
        "not count)")


def printed_value(tb: Any, n: NumberCheck) -> tuple[str | None, str]:
    raw, _v, _h, where = printed_quantity(tb, n)
    return raw, where


UNCERTAINTY_WORDS = re.compile(
    r"uncertaint|standard deviation|\bstd\b|\bs\.?d\.?\b|±|\+/-|repeatab|precision|"
    r"accuracy|error of|deviation of", re.IGNORECASE)


def printed_value_with_context(tb: Any, paper: str, stated: str, value_id: str | None
                               ) -> tuple[Decimal | None, dict[str, Any]]:
    """An uncertainty the paper prints *as an uncertainty*: a finite positive number, printed
    (ledger cell or complete token), with uncertainty wording in its column/row, or in the
    same sentence of the text. A number found anywhere is not enough."""
    raw, val, _h, qual, where = printed_quantity_q(
        tb, NumberCheck(paper=paper, expr="u", inputs={}, stated=stated,
                        stated_value_id=value_id))
    if raw is None or val is None:
        return None, {"verified": False, "why": where}
    if qual in ("lt", "le", "gt", "ge", "approx"):
        return None, {"verified": False,
                      "why": f"{raw!r} is printed as a bound or approximation, not a value"}
    u = abs(val)
    if not u.is_finite() or u == 0:
        return None, {"verified": False, "why": "the uncertainty must be finite and positive"}
    context = where
    if not value_id:   # the sentence that prints the number, not a fixed-width window
        flat = re.sub(r"\s+", " ", tb.full_text(paper))
        for tok, _v, _hh, a, b in text_numbers(flat):
            if tok == raw:
                start = max(flat.rfind(". ", 0, a), flat.rfind("; ", 0, a)) + 2
                ends = [e for e in (flat.find(". ", b), flat.find("; ", b)) if e >= 0]
                context = flat[max(start, 0): min(ends) if ends else len(flat)]
                if UNCERTAINTY_WORDS.search(context):
                    break
    if value_id:
        with tb._db(paper) as c:
            r = c.execute('SELECT row_key, col_key, metric FROM "values" WHERE id=?',
                          (value_id,)).fetchone()
        context = " ".join(str(x) for x in (r or ()) if x)
    if not UNCERTAINTY_WORDS.search(context):
        return None, {"verified": False, "printed": raw,
                      "why": "printed, but nothing near it says it is an uncertainty "
                             f"(context: {context[:120]!r})"}
    return u, {"verified": True, "printed": raw, "where": where, "context": context[:160]}


def verify(issue: AgentIssue, tb: Toolbox) -> tuple[Finding | None, list[str]]:
    notes: list[str] = []
    if issue.paper not in tb.papers:
        return None, [f"unknown paper {issue.paper!r}"]
    text = f"{issue.title} {issue.claim}"
    if ACCUSATORY.search(text) or VERDICT.search(text):
        return None, ["misconduct language: describe the inconsistency, not a verdict"]

    anchors: list[Anchor] = []
    evidence: list[dict[str, Any]] = []
    for q in issue.quotes:
        try:
            n_pages = tb.n_pages(q.paper)
        except KeyError as e:
            notes.append(f"quote dropped ({e})")
            continue
        page = q.page if q.page and 1 <= q.page <= n_pages else None
        if page is None or not quote_in(q.text, tb.page_text(q.paper, page)):
            # the quote is what must be verified; a wrong page number is corrected, not fatal
            found = next((i for i in range(1, n_pages + 1)
                          if quote_in(q.text, tb.page_text(q.paper, i))), None)
            if found is None and quote_in(q.text, tb.full_text(q.paper)):
                found = 0   # spans a page break
            if found is None:
                notes.append(f"quote not found in {q.paper}: {q.text[:60]!r}")
                continue
            if q.page and found:
                notes.append(f"quote is on p. {found}, not p. {q.page}: page corrected")
            page = found or None
        anchors.append(Anchor(doc_id=tb.papers[q.paper].doc_id, page=page,
                              locator=f"text p. {page}", verbatim=q.text[:300]))
        evidence.append({"kind": "quote", "paper": q.paper, "page": page})

    strong = False
    involved = {issue.paper} | {q.paper for q in issue.quotes} | {n.paper for n in issue.numbers}
    for rid in issue.tool_results:
        r = tb.results.get(rid)
        if r is None or "error" in r["result"]:
            notes.append(f"tool result {rid} does not exist or failed")
            continue
        about = (r.get("args") or {}).get("paper")
        hits = {h.get("paper") for h in (r["result"].get("hits") or []) if isinstance(h, dict)}
        if not about and not (hits & involved):   # a global search must hit this issue's papers
            notes.append(f"tool result {rid} ({r['tool']}) found nothing in the papers of this "
                         "issue: dropped")
            continue
        if about and about not in involved and not (hits & involved):
            notes.append(f"tool result {rid} is about {about}, not a paper of this issue: "
                         "dropped")
            continue
        support = supports(r)
        evidence.append({"kind": "tool", "result_id": rid, "tool": r["tool"],
                         "role": "support" if support else "access"})
        anchors.append(Anchor(doc_id=tb.papers[issue.paper].doc_id,
                              locator=f"tool {r['tool']} ({rid})", verbatim=""))
        if support:
            strong = True
        else:
            notes.append(f"{r['tool']} ({rid}) shows what was read, not an inconsistency: "
                         "counts as a lead only")

    for n in issue.numbers:
        printed, stated, half, qual, where = printed_quantity_q(tb, n)
        if printed is None or stated is None:
            notes.append(f"number check dropped: {where}")
            continue
        if qual in ("approx", "pm"):
            notes.append(f"{printed!r} is printed as {'an approximation' if qual == 'approx' else 'a value with an uncertainty'}"
                         ", not an exact value: recomputation cannot show a mismatch; a lead only")
            continue
        # every operand must be a confirmed, exact reading: an uncertain one, or a bound or
        # approximation used as a value, makes this a lead
        weak = []
        for name, vid in n.inputs.items():
            try:
                oraw, _ov, _oh, st = tb.quantity(n.paper, vid)
            except (KeyError, ValueError):
                continue   # compute reports unknown or unparsable operands itself
            if st != "ok":
                weak.append(f"{name}={vid} ({st})")
            elif _cell_qualifier(oraw):
                weak.append(f"{name}={vid} (printed as {oraw!r}, not an exact value)")
        if weak:
            notes.append(f"{n.expr}: operand(s) {', '.join(weak)} were not read with "
                         "confirmed status: recompute after confirming them; a lead only")
            continue
        out = tb.call("compute", paper=n.paper, expr=n.expr, inputs=n.inputs)
        if "error" in out:
            notes.append(f"number check could not be recomputed: {out['error']}")
            continue
        computed = Decimal(str(out["value"]))
        if qual in ("lt", "le", "gt", "ge"):
            # a bound: only a computation outside it (beyond printed precision) contradicts it
            violated = {"lt": computed >= stated + half, "le": computed > stated + half,
                        "gt": computed <= stated - half, "ge": computed < stated - half}[qual]
            if not violated:
                notes.append(f"recomputed {n.expr} = {computed:.6g} satisfies the printed "
                             f"bound {qual} {printed}: dropped")
                continue
        elif abs(computed - stated) <= half:
            notes.append(f"recomputed {n.expr} = {computed:.6g} agrees with the printed "
                         f"{printed}: dropped")
            continue
        notes.append(f"{n.expr}: the formula is the agent's choice; code checked the "
                     "arithmetic and that the operands and printed value exist, not that the "
                     "formula is the right one")
        evidence.append({"kind": "number", "result_id": out["result_id"], "expr": n.expr,
                         "computed": str(computed), "stated": printed,
                         "stated_value": str(stated),
                         "relation": {"lt": "<", "le": "≤", "gt": ">", "ge": "≥"}.get(qual or "",
                                                                                    "="), "printed_at": where})
        anchors.append(Anchor(doc_id=tb.papers[n.paper].doc_id,
                              page=tb.value_page(n.paper, n.stated_value_id
                                                 or next(iter(n.inputs.values()), "")),
                              locator=f"recomputed {n.expr} ({out['result_id']})",
                              verbatim=printed))
        strong = True

    if not evidence:
        return None, [*notes, "no verified evidence left"]
    cap = Severity.major if strong else Severity.minor
    sev = min(issue.proposed_severity, cap, key=ORDER.index)
    f = Finding(
        finding_id=f"F-{uuid.uuid4().hex[:8]}", doc_id=tb.papers[issue.paper].doc_id,
        category=issue.category, status=Status.candidate, severity=sev, detector=DETECTOR,
        anchors=anchors, observed=f"{issue.title}: {issue.claim}",
        expected="", benign_explanations_tried=issue.benign_explanations_considered,
        missing=issue.missing,
        extra={"evidence": evidence, "agent_proposed_severity": issue.proposed_severity.value,
               "severity_cap": cap.value, "verification_notes": notes,
               "label_source": "agent", "require_human": True})
    return f, notes
