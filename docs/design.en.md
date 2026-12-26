# paper-audit design document (English)

Translation of `docs/design.md` (the Chinese design document is the reference; where they differ,
the Chinese text and the code win). Version v0 design, 2026-12-06, with the orchestration update of
2026-12-24.

> "Cases A–E" are five manual investigations done by the project's initiator before the tool
> existed, stripped of papers, authors and institutions. The original write-ups are not in the
> public repository.

---

## 0. What the tool does and does not do

**Does**: the user gives one paper they find suspicious (DOI or PDF). The tool

1. audits that paper in depth (recomputation, value domains, statistical constraints, regularity
   tests, duplicate detection, …);
2. follows the sources the paper itself points to, one hop (the original tables of cited baselines,
   earlier work whose data it shares);
3. with human confirmation, expands to related authors and the group's other papers and compares
   across documents (does the same data appear under different experimental identities?);
4. merges all findings by root cause, tags the dimensions that point towards intent, and writes a
   report and an evidence pack that can be checked.

**Core aim**: separate scientific sloppiness from suspected deliberate misrepresentation of data,
and hand the latter to a person to judge.

**Does not**:

- output a "probability of fabrication" or "authors are guilty". The "deliberate or not" section
  of the report is always filled in by a person;
- bypass paywalls (missing files are listed for the user to supply);
- send anything by itself (letters to authors, PubPeer comments are drafts only);
- let a language model supply DOIs, numbers or citations from memory: every citation comes from
  fetched metadata or the paper's text.

---

## 1. Design principles from five manual investigations

| # | Principle | Basis (case) |
|---|---|---|
| 1 | **The heaviest evidence comes from comparing documents**, not from checking one paper | In A, B, C and D the strongest evidence was cross-document: one curve under different experimental identities, one set of numbers under new labels, baseline numbers copied while claimed as re-run, historical parameters relabelled as another material |
| 2 | **Strong evidence within one paper comes from "recompute + control"** | A: quantities recomputed from a table showed an exact grid and regular offsets; C: pairwise curve comparison within the paper with positive and negative controls; E: arithmetic checks of mIoU and the SD upper bound |
| 3 | **Understand the core claim first** | D: the entry point was "what are the model's inputs and its unknown output", which then showed the normalisation depended on the unknown output |
| 4 | **The largest source of false positives is extraction and semantic error** | Web tools paraphrasing tables produced fake "duplicate rows" (C); mixed metrics produced a fake "huge difference" (E); engineering unit systems produced a fake "six orders of magnitude error" (D); not knowing a group's measurement conventions produced fake suspicions (C) |
| 5 | **Bulk image search across unrelated papers yields almost nothing** | Pairwise bulk image comparison in several cases: 0 true hits, many timeouts; what worked was duplicate search among 2–4 papers from the same setup (A) |
| 6 | **Expansion needs a reason**: a transferable detector or shared data, not "this person is suspicious" | B: "other directions in the same group" yielded almost nothing; E: the reason to expand was that the same detector applied |
| 7 | **Negative and opposite-direction results are first-class** | E: one model's recomputed value came out *lower* than reported, which weakened the "systematically inflated" suspicion; C: table errors in inconsistent directions were judged sloppiness |
| 8 | **Repeats of one root cause are not independent evidence** | E: 35 identical pairs came from one copy; D: two pieces of evidence were one chain |
| 9 | **Validate every detector on known cases first** | B: the first range check missed a known impossible value; A: the first duplicate check took running headers for duplicates |
| 10 | **Language models must not supply facts from memory** | B: one search wrote a DOI that does not exist |
| 11 | **Author disambiguation needs human confirmation** | A: a bibliographic database merged two people with the same name |
| 12 | **Record everything**: why we continued, why we withdrew, what was not done | none of the cases could be replayed exactly for lack of a process log |

---

## 2. Architecture

```
                   ┌──────────── Human in the loop (CLI → local web UI) ────────────┐
                   │   author confirmation · candidate selection · finding review ·  │
                   │   report approval                                               │
                   └─────────────────────────────────────────────────────────────────┘
                                         ▲   │
Orchestrator (two tiers: baseline + agent screen → escalation rules → agent deep dive;
              every step logged)
 ├─ M1  Acquire       DOI → metadata / full text / SI / versions; needs.md + inbox/
 ├─ M2  Extract       PDF → text / tables / vector curves / raster curves / images (anchored)
 ├─ M3  Understand    LLM: claim card + semantic and experimental-identity annotation
 ├─ M4  Ledger        SQLite: values, curves, images, experimental identities
 ├─ M5  Detectors     plug-in detectors, T0 / T1 / T2
 ├─ M6  Provenance    one hop: cited baselines' original tables, earlier work with shared data
 ├─ M7  Investigate   author disambiguation → candidates → human selection → expansion edges →
 │                    stop rules
 ├─ M8  Fingerprint   cross-document index: numbers / curves / table rows / images
 ├─ M9  Review        agent issues → evidence check (agent/evidence) ↔ refuter from another
 │                    model family → rule-based adjudication
 ├─ M12 Agent         investigation tools (agent/tools) · screen · deep-dive loop · group level
 ├─ M10 Synthesis     root-cause merge → dimension tags → report / evidence pack
 └─ M11 Audit log     audit_run / finding / expansion_edge / review_decision
```

**Orchestration (since 2026-12-24; details in `HANDOVER.md` §2.1)**

1. **Tier one, every paper**: the deterministic baseline of M2–M5 (extraction, recomputation,
   value domains, statistical constraints, duplicate detection) and the M8 cross-paper fingerprint
   comparison; then an **agent screen** — a quick read with a budget, which sees the baseline
   results and the cross-paper context and outputs anchored suspicions.
2. **Escalation rules** (deterministic code, `agent/escalate`; any one triggers a deep dive,
   ordered by weight): the seed paper; a cross-paper match judged P-candidate or worse (weaker:
   unexplained shared data, i.e. reporting_issue / pending); a baseline problem on a main result;
   a baseline problem of major or above whose relation to the main result is unknown (no claim
   card: cannot be excluded, lower weight); a citation link to the seed's evidence
   (`investigate/candidates.yaml`); an anchored suspicion from the screen. The agent can add papers
   to the deep-dive list, never remove them; over budget, papers are ordered by priority and those
   left out are reported as "not deep-dived for budget".
3. **Tier two, deep dive**: open-ended agent investigation through the M12 tools: read the full
   text and page images, query the ledger, run detectors and recomputations, search the paper set,
   open the group's other papers, request files. The agent decides what to check and which leads
   to follow.
4. **Verification and adjudication**: every issue the agent reports is checked by
   `agent/evidence` — quotes must be in the paper, tool results must exist in this run's log,
   numbers are recomputed by code from the ledger (an "error" that agrees with the printed value
   within its precision is dropped), and verdict-like wording is rejected. Severity is the lower
   of the agent's proposal and the cap for its evidence (quotes only → minor; a verified numeric
   mismatch or tool result → major; the agent can never give critical). Then a refuter from
   another model family looks for benign explanations (it can only mark an issue contested, never
   delete it), `rules.yaml` adjudicates, and a person judges intent. What the agent read is
   measured from the tool log: a screen that read under half the pages is "partial", a pass that
   ran out of steps or hit model errors is "incomplete"; neither counts as "screen found nothing"
   or towards the clean run of the stop rule. Experimental identities the rules cannot read can be
   recorded by the deep-dive agent with a quote (`record_identity`, verified by code); pending
   cross-paper matches are then reclassified by the same P rules.
5. The **state machine** still owns tiers, budgets, human gates, resumption and the audit log; it
   no longer prescribes which questions the agent asks about a paper.

The original principle (before 2026-12-24) was "orchestrate with a deterministic state machine,
no free-running agent loop; call the LLM only at fixed nodes". It was replaced by the two tiers
above; the fixed-node LLM tasks (claim card, table annotation, method review, …) remain as tools
and inputs of the agent.

---

## 3. Run modes

Two modes only. In both, every computational detector (recomputation, value domains, duplicates,
fingerprint comparison) is deterministic code; the modes differ only in where the language model
of the understanding (M3) and review (M9) layers comes from.

| Mode | Language model | Use | Notes |
|---|---|---|---|
| **api** | the user's own API key (Anthropic / OpenAI / OpenAI-compatible / Ollama) | batch, unattended | pluggable providers; no key in the repository; keys come from environment variables |
| **agent-hosted** | an external coding agent (e.g. Claude Code, Codex) acts as the model layer | interactive deep dives, no key | deterministic capabilities are CLI subcommands; the agent annotates and writes JSON back by schema; every annotation must point back to the text |

Without a model, only the deterministic baseline and cross-paper comparison run; checks that need
the understanding layer (claim card, main-result tests, agent screen and deep dive) are recorded
as not run, and the report says so (e.g. "not screened", or treated as baseline_open because it
is unknown whether a problem lies on a main result). A scripted provider allows dry runs without
a model.

Cross-checking fallback: with only one model vendor, a different model of the same family acts
as refuter and the report states "no cross-family check". In agent-hosted mode the refuter can be
another agent (e.g. Claude Code proposes, Codex refutes).

---

## 4. Modules

### M1 Acquire

| Function | Implementation |
|---|---|
| Metadata | Crossref REST, OpenAlex |
| Open-access full text | Unpaywall → arXiv → Europe PMC / PMC → publisher OA pages |
| Publication status | Crossref correction/retraction relations, Retraction Watch data (via Crossref), PubPeer (access to be confirmed) |
| Versions | preprint ↔ version of record ↔ SI ↔ erratum |
| Missing files | `needs.md` (what is missing, why, priority); the user drops files into `inbox/`, matched by sha256 |
| Identity check | title / DOI on the PDF's first page against the metadata |

Rules:
- every file records source URL, time fetched, sha256 and status (`fetched` / `not_open_access` /
  `failed(reason)`);
- a failed fetch does not mean "no data"; the report says so;
- **every DOI in a report must exist in the local metadata cache** (checked by code).

### M2 Extract

| Object | Main path | Alternative / check | Gates |
|---|---|---|---|
| Text | pdfplumber words + bbox | pdftotext -layout | detect two-column run-on, duplicate text layers (review-copy leftovers), control characters |
| Tables | word bboxes clustered into rows and columns | Docling; page render + vision model | expected row/column count; continuation pages; cells keep `raw` and `parsed` |
| Numbers | own `numparse` | — | U+2212 minus, `E + 03`, number glued to unit, flattened superscripts, thousands separators, ranges, ±; failure → `extraction_failed`, never a filled-in 0 |
| Vector curves | pdfplumber `curves/lines/rects` + tick-label bboxes → axis calibration (linear/log) | pdfminer raw path objects | marker = geometric centroid (triangle: mean of vertices), hollow markers de-duplicated, legend samples filtered, CMYK handled |
| Raster curves | OpenCV colour masks → connected components → centroids | manual points | pixel resolution and error recorded; manual points marked `manual_estimate` |
| Images | pdfplumber enumeration + pypdfium2 decode/crop | full-page render | page furniture filtered by cross-page frequency; roles (experimental / schematic / logo / scale bar) |
| Captions and in-figure labels | text + vision model | — | compared with the conditions named in the body text |
| Equations | page render + vision model → LaTeX | — | the text layer is not trusted where symbols are lost |

**Second path on demand**: only when a cell or curve point cited by a candidate finding is about
to become major is it extracted again by an independent path; disagreement marks it
`extraction_uncertain` and caps the finding at minor.

**Forbidden**: reading tables or numbers through tools that rewrite content (e.g. web fetches
paraphrased by a summarising model).

### M3 Understand (language model)

Outputs (constrained by JSON schema):

1. **Claim card**: core claims; the numbers / tables / figures supporting each; the "better"
   direction of every metric; data nature (measured / fitted / simulated / cited / derived).
2. **Semantic annotation**: `method / dataset / metric / condition` for every table and curve.
3. **Experimental identity**: `sample / material / instrument / distance / temperature / date /
   run`, written to the `identities` table.
4. **Metric ontology check**: whether metrics with the same name mean the same thing (e.g. mIoU vs
   class accuracy).

Constraint: every annotation must point back to a verbatim span of the text (checked by code),
otherwise it is dropped.

### M4 Ledger (SQLite)

```
documents(id, doi, version, role{main|si|preprint|erratum|patent|thesis}, sha256, source_url, access_status)
values(id, doc_id, page, bbox, raw, parsed, precision, unit, table_id, row_key, col_key,
       method, dataset, metric, identity_id, data_nature, extraction_method, status)
curves(id, doc_id, figure, panel, x_scale, y_scale, points_json, source{vector|raster},
       px_resolution, identity_id, status, data_nature)
images(id, doc_id, page, bbox, sha256_pixels, phash, role)
identities(id, doc_id, sample, material, instrument, condition_json, verbatim)
claims(id, doc_id, statement, supporting_refs_json, better_direction_json)
```

### M5 Detectors

Common interface:

```python
class Detector(Protocol):
    id: str                 # "numeric.mean_bounds.v1"
    tier: Tier              # T0 / T1 / T2
    requires: set[str]      # missing prerequisites → not_run, never pass
    def applicable(self, ctx) -> bool: ...
    def run(self, ctx) -> DetectorRun: ...  # findings + n_tested + coverage + duration
```

**T0 (every paper)**

| Detector | What it does |
|---|---|
| `recompute.derived` | recompute means / SDs / ratios / percentages / summary rows / ranks with rounding-interval arithmetic |
| `range.metric_domain` | value domains from `metrics.yaml` (e.g. BD-rate ≥ −100 %, SSIM ≤ 1) |
| `physics.bounds` | physical limits from the domain packs (e.g. ADEV vs time-domain jitter, pixel budgets, frame rate vs latency) |
| `stats.constraints` | min ≤ mean ≤ max, SD upper-bound inequality, attainable p values, chi-square recomputation |
| `pattern.grid` | distance to the nearest integer / whole angle, against the paper's other data |
| `pattern.sequence` | differences and randomness tests of repeated-measurement series (saw-tooth, periodic, too smooth) |
| `dup.table_rows` | duplicate rows and duplicate blocks within and across tables; deterministic relations within a table as counter-evidence |
| `consistency.text_vs_tables` | every number in abstract / body / conclusion traced back to the tables and figures |
| `dup.curves_intra` | pairwise curve comparison within the paper, with positive and negative controls |
| `dup.images_intra` | exact hash + pHash (8 orientations) within the paper |
| `provenance.baseline_tagging` | source of every baseline cell: run by the authors / cited / not stated |
| `meta.publication_status` | retractions, corrections, PubPeer, version differences |

**T1 (when triggered)**: raster curve digitisation; time-series overlay (shift search, turning
moments, high-frequency residual correlation); local image matching within a small same-setup
group (SIFT/ORB + RANSAC); static review of code repositories (data splits, checkpoints or
thresholds chosen on the test set).

**T2 (on demand)**: physical comparison with independent external data; refitting and
sensitivity analysis; spectral noise fingerprints.

Every detector must pass fixtures before it ships: at least one known positive and one known
negative.

### M6 Provenance (one hop)

- From the M3 annotation (and markers in table rows, columns and text), find which paper each
  baseline number is claimed to come from; fetch its original table (or list it in `needs.md`).
- Cell-level matching, outcomes: `copied_disclosed` / `copied_undisclosed` /
  `copied_claimed_rerun` / `misassigned_rows` / `protocol_mismatch` / `independent`.
- Never search the web for numbers; read the original table. Theses and preprints are often
  easier to extract than the journal version.

### M7 Investigate

Flow:

```
① author disambiguation: OpenAlex author + ORCID + affiliation + co-author network
   → high / check / unlikely → [human confirmation]
② candidates: by author, citing, cited; patents and theses supplied by the user
③ ranking: same setup / sample / dataset > cited as baseline > same method lineage >
   same author, other direction
④ [human selection], with the expected size shown
⑤ each selected paper runs M1–M5 T0 and enters M8
⑥ each expansion writes an expansion_edge (trigger rule, reason, result)
⑦ check the stop rules
```

Expansion triggers (`triggers.yaml`):

| ID | Condition | Action |
|---|---|---|
| X1 | grade-A problem or identity conflict in the seed | papers of the same first author on the same topic |
| X2 | shared setup / sample / dataset | every document using it (patents, posters, preprints, SI included) |
| X3 | identical main-result numbers in two papers | digitise and compare both papers' figures |
| X4 | a cross-document hit on a main result or selling point | escalate to group-level tests |
| X5 | PI control | sample the PI's own papers without the student, and other students' papers: individual or group? |
| X6 | contradictions between versions | preprint, erratum, other versions |

Stop rules: the chain of earlier work ends; N consecutive papers (default 3) are clean at T0; we
have left the same setup / method lineage; the remaining questions can only be answered by raw
data (→ a data-request list).

### M8 Fingerprint (cross-document)

| Index | Implementation | Filters |
|---|---|---|
| exact numbers | hash of `(raw, significant digits)` | drop ≤ 2 significant digits and common constants |
| curves | resampled to a common grid; tolerance ~0.6 % vector, ~2 % raster (configurable) | self-comparison as positive control |
| table rows | normalised row-vector hash + partial matches | legitimate re-reports under the same conditions marked separately |
| images | pixel sha256 / pHash; local matching only within a selected small group | non-experimental images filtered first |

A hit is not a finding by itself; it goes through the P-dimension questions (§5.2). A library
index of papers audited in earlier runs (exact fingerprints only) gives leads outside the set.

### M9 Review

- **Proposer**: writes raw detector hits as findings; reads the paper for method problems no
  detector covers (circular validation, test-set leakage, …). Since 2026-12-24 the deep-dive agent
  proposes issues through the evidence check.
- **Refuter** (another model family than the proposer): looks for benign explanations; can only
  add a `CONTESTED` mark with reasons, never delete a finding.
- **Adjudicator**: rules only (`rules.yaml`, versioned). Examples: no anchor → info; with
  `extraction_uncertain` → at most minor; critical must list the benign explanations excluded,
  otherwise major.
- Every model call is cached by prompt hash, with the model version recorded.

### M10 Synthesis

- Merge findings by root cause.
- Tag each group with `category` / `status` / `intent_tags`.
- Direction statistics count root causes, listing those favouring and disfavouring the authors
  separately; no significance tests on a selected sample.
- Output `REPORT.md`, `report.json`, `evidence.zip` (sha256 list, highlighted page images, CSV,
  scripts) and a draft data-request letter. The "deliberate or not" section stays empty.

### M11 Audit log

`audit_run.jsonl` (every detector run, passes included), `finding.json`, `expansion_edge.json`,
`review_decision.jsonl` (with downgrade reasons and the original candidates). Each detector
records `n_tested`, `n_candidates` and duration.

---

## 5. Finding model

### 5.1 Three independent fields

**category** (what kind of problem):
`numeric_inconsistency` · `data_reuse` · `statistical_anomaly` · `methodology` · `overclaim` ·
`provenance` · `citation` · `reproducibility` · `publication_status` · `typo_or_formula` · `other`

**status** (how far it has been checked):
`candidate` · `confirmed_inconsistency` · `explained_benign` · `downgraded` ·
`insufficient_evidence` · `extraction_uncertain` · `pass_at_tested_scope` · `not_run`

**intent_tags** (dimensions pointing towards intent; may be empty):

| Tag | Meaning |
|---|---|
| **D** Direction | the problem pushes a core claim in the authors' favour (by the claim card); the opposite direction is recorded too (`D-`) |
| **P** Provenance misrepresentation | the source or experimental identity of data is misstated (see 5.2) |
| **G** Generation signature | regularities real measurements rarely show: exact grids, saw-tooth, shifted copies, too smooth |
| **R** Recurrence | recurs across papers, students or fields |
| **E** Exhausted benign | benign explanations tried and excluded |

### 5.2 P dimension: legitimate vs deceptive reuse

Four questions, in order:

1. **Disclosed**: does the text, caption or a citation state the reuse?
2. **Identity consistent**: do the two places name the same sample, conditions, instrument,
   material?
3. **Role**: is the reused data background / control, or presented as new evidence?
4. **Core**: does it support a core claim of the claim card?

```
disclosed + identity consistent                  → legit_reuse (recorded, not a problem)
not disclosed + identity consistent              → reporting_issue
identity conflict                                → P-candidate
identity conflict + new evidence + core claim    → P-strong (still has to pass E)
```

An identity conflict can have innocent causes (wrong figure inserted, caption not updated), so
P-strong must pass E and be judged by a person.

### 5.3 JSON example

```json
{
  "finding_id": "F-0007",
  "root_cause_id": "RC-02",
  "doc": {"doi": "10.xxxx/example", "version": "version_of_record"},
  "category": "data_reuse",
  "status": "confirmed_inconsistency",
  "intent_tags": ["P", "D"],
  "severity": "major",
  "detector": "fingerprint.curves.v1",
  "anchors": [
    {"doc": "A", "page": 5, "figure": "3b", "bbox": [0,0,0,0], "verbatim": "..."},
    {"doc": "B", "page": 4, "figure": "2",  "bbox": [0,0,0,0], "verbatim": "..."}
  ],
  "observed": "10/11 points match within 0.6%; labelled as different experiments",
  "p_questions": {"disclosed": false, "identity_consistent": false, "role": "new_evidence", "core": true},
  "direction": {"favors_authors": true, "reason": "lab result presented as field result"},
  "benign_explanations_tried": ["same run plotted twice", "caption not updated"],
  "counterchecks": ["other curves in both papers do not match"],
  "missing": ["raw time series"],
  "refuter": {"model": "...", "contested": false, "notes": ""},
  "human_review": {"required": true, "decision": null}
}
```

---

## 6. Technology

| Layer | Choice |
|---|---|
| Language | Python ≥ 3.11 |
| PDF | pdfplumber / pdfminer.six (MIT), pypdfium2 (Apache-2.0 / BSD-3, rendering and images), Docling (optional). No AGPL dependencies (e.g. PyMuPDF), to keep the MIT project usable |
| Images | OpenCV, scikit-image, imagehash |
| Numbers | numpy, scipy; rounding intervals with `decimal` |
| Data model | pydantic v2 |
| Storage | one directory per case + SQLite + JSONL |
| Language models | provider interface: Anthropic / OpenAI / OpenAI-compatible / Ollama; optional dependencies |
| Configuration | YAML: metrics / domain packs / rules / triggers |
| Interface | CLI (click), local web UI |
| Tests | pytest; synthetic injection, public corrections/retractions, private regression set (not in the repository) |

## 7. Case directory (at run time)

```
cases/<case_id>/
├── case.yaml          # seed, the user's suspicions, mode, budget
├── sources/           # fetched automatically (with sha256, URL)
├── inbox/             # files the user adds
├── needs.md           # missing files
├── ledger.sqlite
├── annotations/       # claim card, semantic annotations (model or human)
├── findings/          # finding.json
├── logs/              # audit_run.jsonl, expansion_edge.jsonl, review_decision.jsonl, llm_cache/
└── report/            # REPORT.md, report.json, evidence.zip
```

## 8. Milestones

| Stage | Content | Acceptance |
|---|---|---|
| M-a | M1 + M2 + M4 + extraction test set | number / table extraction accuracy; every known extraction trap has a test |
| M-b | M3 + T0 detectors + M9 + M10 | a single-paper deep audit reproduces the single-paper positives of the private regression set without flagging its known negatives |
| M-c | M6 + M8 (manually chosen paper set) | reproduce cross-document positives (copied baselines, relabelled numbers, curves under new identities) without flagging legitimate reuse |
| M-d | M7 automatic expansion + human gates + web UI | from a seed paper to related papers, every expansion edge recorded |
| M-e | T1 / T2 detectors | local image reuse, shifted copies of time series |
| M-f | independent test set | false-positive rate and human confirmation rate on papers not used in design |

## 9. Evaluation

- Cases used to design rules serve only as regression tests, never to report performance.
- Metrics: extraction accuracy, cell localisation accuracy, identity annotation accuracy,
  human confirmation rate of candidates, false-positive rate on known negatives, time and cost per
  paper, root-cause de-duplication rate.
- No "fabrication detection rate" is reported: the samples are chosen by suspicion.

## 10. Ethics and law

See [`ETHICS.md`](../ETHICS.md). In short: a report is a screening result, not an accusation;
authors with the same name must be confirmed by a person; no case is named in the public
repository; page images in evidence packs are for personal checking only; publishers' access terms
are respected.
