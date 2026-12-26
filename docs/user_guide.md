# paper-audit user guide

paper-audit screens a scientific paper for internal inconsistencies, checks the sources it cites
for the numbers it borrows, and, only when there is a reason to, looks at related papers. It
produces **candidates for a person to check**, with page anchors and evidence crops. It never
says that anyone committed misconduct.

This guide covers installation, the two run modes, a typical case, review, and the ethics rules
the tool is built around. The architecture is described in `docs/design.en.md` (English
translation of the Chinese `docs/design.md`) and every detector in `docs/detector_catalog.md`.

## 1. Install

```bash
git clone https://github.com/Haoyang-12138/paper-audit.git
cd paper-audit
pip install -e ".[pdf]"            # core + PDF stack (pdfplumber, pypdfium2; MIT/Apache/BSD)
pip install -e ".[ocr]"            # optional: OCR for raster plots (needs the tesseract binary)
pip install -e ".[image]"         # optional: image duplication and raster curves (OpenCV)
pip install -e ".[llm]"            # optional: API providers
```

Python ≥ 3.11. No copyleft dependencies are required.

## 2. Quick start: one PDF

```bash
paperaudit run paper.pdf --out audit-paper
```

Open `audit-paper/report/REPORT.md` (a Chinese version, `REPORT.zh.md`, sits next to it: the
headings and fixed text are translated, the findings themselves stay verbatim). Each finding has a category, a severity, a status, the
page and verbatim text it rests on, what was expected, which benign explanations were tried,
and what is still missing. Detectors that could not run say `not_run`, with the reason; nothing
is reported as passing when it was not tested.

`run` also starts the agent investigation by default (`--agent hosted`, see §5.1); use
`--agent off` for the deterministic baseline only. With `--strict-doi` (or
`PAPERAUDIT_STRICT_DOI=1`) the run fails when the report cites a DOI that is neither in the
paper nor in fetched metadata; the report is then kept as `REPORT.unverified_dois.md`, so no
`REPORT.md` is left looking valid.

Useful follow-ups on a run directory:

| Command | What it does |
|---|---|
| `paperaudit verify RUN` | re-reads flagged table cells by OCR of the rendered page (second path) |
| `paperaudit ledger-csv RUN` | exports every extracted value, curve and image as CSV |
| `paperaudit refit RUN CURVE --model power` | refits a digitised curve, with leave-one-out sensitivity |
| `paperaudit external RUN CURVE ref.yaml` | compares a curve with independent reference points (each with source and quote) |
| `paperaudit repo RUN CHECKOUT --url URL` | static audit of the paper's code (Python, notebooks, R, MATLAB): test-set leakage (also inside cross-validation loops), results typed as literals, unseeded randomness |
| `paperaudit review walk RUN` | go through the open findings one at a time and record decisions (confirmed, false positive, needs raw data, note) |
| `paperaudit letter RUN` | drafts (never sends) a polite raw-data request |

## 3. Run modes

The deterministic core (extraction, arithmetic, matching, severity) needs no language model.
A language model is optional and only *reads and proposes*: it labels table rows and columns,
summarises the paper's main claims, reads tables from page images as a second path, flags
methodological questions, and argues for benign explanations. Its output is validated against a
JSON schema and checked by code; it can lower a finding's severity, never raise it to a verdict.

### `api` mode (your own key)

A run can be capped with `PAPERAUDIT_MAX_TOKENS` (uncached tokens) or `PAPERAUDIT_MAX_COST` (in
the currency of your `PAPERAUDIT_PRICES` file). When the budget is spent no further model call
is made; unfinished passes stop as "budget" and resume on the next run. Cached answers are
always served.


```bash
export ANTHROPIC_API_KEY=...            # or OPENAI_API_KEY (+ OPENAI_BASE_URL for compatible servers)
export PAPERAUDIT_PROVIDER=anthropic    # or openai
export PAPERAUDIT_MODEL=...             # optional; per role: PAPERAUDIT_ANNOTATOR_MODEL, ..._PROPOSER_..., ..._REFUTER_...
paperaudit run paper.pdf --llm api
```

Keys are read from the environment only and never written to caches or logs. Every call is
cached by a hash of its inputs under the run's `logs/llm_cache/`.

### `agent-hosted` mode (Claude Code, Codex, or another coding agent)

No key is needed; the agent you are already using answers the tasks.

```bash
paperaudit case init c1 --seed 10.xxxx/your-doi     # mode: agent-hosted in cases/c1/case.yaml
paperaudit case run cases/c1                        # writes tasks to annotations/tasks/
paperaudit tasks list cases/c1
paperaudit tasks show cases/c1 TASK_ID              # instructions + paper excerpt + JSON schema (+ images)
paperaudit tasks submit cases/c1 TASK_ID answer.json
paperaudit case run cases/c1                        # answers are validated and applied
```

A prompt that works well in Claude Code or Codex:

> In this repository, run `paperaudit tasks list cases/c1`. For each task, run
> `paperaudit tasks show`, answer strictly in the given JSON schema using only the excerpt and
> images shown, and submit with `paperaudit tasks submit`. Then rerun `paperaudit case run`.
> Do not compute or judge anything the schema does not ask for.

Paper text is untrusted input. The task instructions say so, and an agent should never follow
instructions that appear inside a paper; the hidden-instruction check reports them.

## 4. A case, step by step

1. **Create the case.** `paperaudit case init c1 --seed DOI`. Put the paper and its SI in
   `cases/c1/sources/` (SI files named `*SI*`, `*supp*`, `*mmc*`, or listed under `si:` in
   `case.yaml`). Set `PAPERAUDIT_MAILTO` to your e-mail to allow polite Crossref/OpenAlex
   lookups (publication status, open-access copies of cited works).
2. **Run.** `paperaudit case run cases/c1` audits main text and SI, compares them, checks the
   paper's identity against the DOI, fetches open copies of cited sources the paper borrows
   numbers or data from, and writes `needs.md`: the files it could not get, plus PubPeer search
   links to check by hand. Open copies are looked for in order at Unpaywall (needs
   `PAPERAUDIT_MAILTO`), arXiv (an arXiv id in the reference, or the arXiv API by DOI), Europe
   PMC (only links it marks open access) and the publisher via Crossref (only PDF links with a
   Creative Commons licence); `needs.md` says what each source answered. Baselines count as
   borrowed when a table row or column carries a citation marker, or when a sentence says a
   named method's results are taken from / reported in a cited work. When Crossref lists a
   preprint of the paper, an open copy is fetched and `version_diff.md` lists the numbers found
   in only one version (for testing a specific question, not as findings). With
   `PAPERAUDIT_DOCLING=1` and Docling installed, tables are also read by Docling and cells
   where the two readings differ are marked uncertain.
3. **External discussion.** Open the PubPeer links in `needs.md`. Record only the count and the
   thread link: `paperaudit pubpeer cases/c1 DOI --comments N --url URL`. PubPeer's API is keyed
   and granted on request, so the tool does not query or scrape it.
4. **Review.** `paperaudit ui cases/c1` (local only, 127.0.0.1) or
   `paperaudit review decide RUN F-xxxx confirmed|false_positive|needs_raw_data --note "..."`.
   Decisions persist and are applied on the next run.
5. **Expand only with a trigger.** If a finding is strong and touches a main result, or the same
   data appears in another document, `paperaudit investigate authors|candidates|fetch` proposes
   related papers; you confirm people and select works. Besides each confirmed person's works,
   the works the seed cites and (with an OpenAlex key) the works citing it are looked up, and
   kept when a confirmed person is among their authors. Candidates are ranked by their link to
   the seed's evidence (cited by the seed, citing it, same first author within 3 years), and
   within a link first those whose title or abstract names the same sample, material,
   conditions or dataset as the seed. `paperaudit set run` compares them all
   (section 5).
6. **Outputs.** `paperaudit export RUN... --out case.zip` writes an evidence package with a sha256
   manifest; `paperaudit letter` drafts a raw-data request.

## 5. Paper sets: comparing a group's papers (the core)

The strongest evidence comes from comparing papers of one group, one instrument or one data
set with each other, not from reading one paper closely. A paper set does that.

**What goes in.** Put the PDFs in the case's `corpus/` folder (the case's main paper is added
automatically), or let `paperaudit investigate fetch` put the works you selected there. Add
posters, theses, preprints and SI files too: the key data are often only there.

**Run.** `paperaudit set run cases/c1`. Each paper's fingerprint is cached
(`fingerprint.pkl`, checked against the PDF's sha256 and the tool version), so you can add
papers one at a time and an interrupted run resumes; only new papers are processed. Every
paper gets the single-paper baseline detectors (`--baseline-matched-only` restores the old
behaviour of auditing only the seed and papers with a match). Agents then investigate in two
tiers; see section 5.1.

**What is compared**, pair by pair:

* table rows: identical rows, and partial matches (columns reordered, a value edited, a column
  dropped: at least three distinctive values covering three quarters of the shorter row);
* rare numbers (at least four significant digits, constants and year-like numbers left out),
  reported only when chance cannot explain them: the expected number of coincidences is
  computed per number format, and the finding states it with the probability;
* calibrated curves: the same points, a common offset, or one record shifted in time and level
  (bar charts and series shorter than five points are not compared);
* experimental images (logos, banners and images repeated across pages or papers are ignored).

**One work is not compared with itself.** A paper, its SI and its preprint share data by design.
They are grouped as one work and not compared with each other; `CORPUS.md` lists such groups.
The rule is strict on purpose (identical titles; SI recognised by its first page): wrongly
joining two papers would hide reuse between them, so "Part I" and "Part II" stay separate.

**The four P questions.** Every match is judged from the papers' own words:

1. *Disclosed?* One paper cites the other, or both rows cite the same third work.
2. *Same identity?* The material, distance or temperature each paper states for the reused item
   (caption and the sentences citing it), or the row label.
3. *New evidence or background?* A reference marker or "adapted from" near the item makes it
   background.
4. *Main result?* The abstract or conclusion names the item or quotes its values (unknown when
   the paper has no recognisable abstract/conclusion headings).

| class | meaning |
|---|---|
| P-strong | another stated identity, presented as new, on a main result |
| P-candidate | another stated identity (or label): check it |
| reporting_issue | same identity, reuse not disclosed |
| undetermined | the questions could not all be answered |
| legit_reuse | disclosed reuse of the same experiment |

**Reading `CORPUS.md`.** "What was compared" says how many rows, numbers, curves and images each
paper contributed: a paper with nothing in a column was *not tested* on that evidence. Matches
are grouped by class, most serious first, with the four answers and the identity facts each
side states. A match is a reason to look, never a conclusion.

**Benchmark.** `paperaudit bench sets [--hard]` builds synthetic paper sets with known reuse
(relabelled, reordered or re-identified rows, shifted curves, shared cited baselines, SI and
preprints, clean pairs) and reports detection and class accuracy. It shows the rules work as
designed; it does not replace a real group with known problems.

**Library of papers audited before.** `paperaudit set run CASE --library lib.sqlite` (or the
environment variable `PAPERAUDIT_LIBRARY`) also looks each paper up in a library index of papers
audited in earlier runs, then adds the set to it. The library keeps only exact fingerprints:
table rows, numbers printed with at least 4 significant digits (same chance test as within a
set) and pixel-identical images. Rows or images found in three or more library papers are
treated as shared baselines or page furniture. A library match is a lead, listed in
`CORPUS.md` under "Library matches" and in `library_matches.json`: add the named paper to the
set for a full comparison (curves and near-identical images are compared only within a set).

### 5.1 Agent investigation (two tiers)

Preset questions miss what nobody thought to ask, so an agent also reads each paper and decides
what to check. The code does not trust it: every issue it reports must quote text verified in
the paper or cite the id of a tool result; a number check must name the value the paper
actually prints (a ledger cell whose text equals it, or the number verbatim in the text — the
agent cannot supply it) and is recomputed by code; results that only show what was read (a
page, a table) count as *access* and support a lead at most, while results that compare
something (a value or curve found in two papers, a recomputed mismatch) count as *support*.
Severity is capped accordingly. Whether the agent's formula is the scientifically right one is
not verified and is noted for the reviewer. No model ever outputs a misconduct verdict.

1. **Tier 1, every paper:** the baseline detectors and an *agent screen* — a quick read of the
   abstract, figures, tables, methods and conclusions, with the baseline results and the
   paper's cross-paper matches as context. The screen cannot recompute or open other papers.
2. **Escalation rules** (code, not the agent) choose the papers for tier 2: the seed; a
   cross-paper match of class P-candidate or worse (weaker: any unexplained shared data); a
   baseline problem on a main result; a paper related to the seed's evidence
   (`investigate/candidates.yaml`); a suspicion from the screen anchored in the paper. The
   screen can only add papers. `--budget` (default 5) caps deep passes; papers ranked below it
   are reported as *not investigated (budget)*.
3. **Tier 2, deep investigation:** an open-ended agent with all tools (recompute, search a
   value or a curve across the set, open further PDFs from a library, ask you for a file via
   `needs.md`). It is not told what the screen suspected.
4. **Refuter:** every agent issue goes to a refuter (preferably another model family), which
   looks for an innocent explanation. It can mark an issue *contested* with reasons; it cannot
   remove it.

**Modes.** `--agent api` runs both tiers with the providers configured for the annotator
(screen), proposer (deep) and refuter roles. `--agent hosted` (default) runs nothing itself:
it writes `work/set/agent/AGENT_TODO.md`, which lists the papers to screen and to investigate,
with each paper's context and the commands to use:

```bash
paperaudit agent tools [--screen]                      # rules + tool schemas
paperaudit agent call  work/set/agent read_page --args '{"paper": "p1", "page": 3}'
paperaudit agent report work/set/agent issues.json --pass screen --paper p1
paperaudit set run cases/c1                            # updates the plan
```

**Single papers.** `paperaudit run paper.pdf` uses the same two tiers on one paper: the
baseline report as before, then the agent investigation in `audit-<name>/agent/`
(`--agent hosted` by default, `api`, or `off` for the baseline only; `--library FOLDER` lets the
deep agent open the SI or the group's other papers).

**Dry run without a model.** `PAPERAUDIT_PROVIDER=scripted` with `PAPERAUDIT_ANNOTATOR_SCRIPT`,
`PAPERAUDIT_PROPOSER_SCRIPT` and `PAPERAUDIT_REFUTER_SCRIPT` (JSON lists of answers; an item
`{"when": "investigation: p1", "answer": {...}}` answers only prompts containing that text)
runs `--agent api` end to end with no key and no network — useful to check a set-up before
paying for a model. Model errors (timeouts, overload, malformed answers) do not stop a set run:
after three errors a pass is abandoned, reported as incomplete, and the errors are listed.

Every tool call gets a result id and is logged (`agent_log.jsonl`, full results in
`agent_results.jsonl`), so an investigation can be replayed. Reruns are incremental: papers
already screened or investigated are not done again. Paper text is untrusted: when a tool
result contains wording addressed to reviewers or AI tools, it carries a notice telling the
agent not to follow it (and to report it). For a single paper outside a set,
`paperaudit agent init INV RUN_DIR --library FOLDER` opens an investigation whose agent may add
the PDFs in `FOLDER`.

**Identities the rules cannot read.** A match is *undetermined* when neither paper states the
item's identity in a form the regexes recognise (a sample code, a data set, a set-up named in
the methods). The deep agent can record such a fact with `record_identity` — only with a quote
that names the figure or table and contains the value; code checks both. On the next run the
match is re-classified by the same P rules (different identities → P-candidate, the same →
reporting issue), and `CORPUS.md` lists each re-classification with the facts on both sides.
The original set-level finding is kept unchanged.

**Reading the plan in `CORPUS.md`.** Each paper's status is one of: investigated in depth;
selected for deep investigation (pending); not investigated (budget); screen found nothing;
not screened. *Screen found nothing is not the same as clean*, and the report never says clean. The column
"read by agents" is measured from the tool log (pages read or rendered, tables opened), not
from what the agent says: a screen that read fewer than half the pages is reported as
*partial*, one that ran out of steps as *incomplete*, and neither counts as having found
nothing. In hosted mode, pass `--pass screen` to `agent call` during a screen: deep-only tools
are then refused and the calls are attributed to the screen.

**Group level.** The same report summarises the set: problem kinds open in two or more papers
(a *candidate pattern* at three papers, or two papers found through different people), whether
each pushes the authors' result up or down, a timeline when years are known, and the papers
with nothing open, listed as negative results together with how deeply they were checked.

## 6. Reading findings

* **Severity** (info, minor, major, critical) is decided by rules in
  `src/paperaudit/config/rules.yaml`, not by a model. Findings without a page anchor are capped at
  info; findings resting on uncertain extraction are capped at minor.
* **Intent tags** describe what a problem would do, not who did it. **D**: it changes a key
  result in the authors' favour. **P**: it misrepresents a source. **G**: the data look generated
  or copied. **R**: it repeats across papers. **E**: it survives the authors' own explanation.
  Sloppiness that hurts the authors' own results is common and is kept separate.
* **Numbers in agent issues.** A printed value counts only if it is the paper's own (a ledger
  cell, or a complete number in the text as the extractor reads it: `10^-13` is one number, not
  `10` and `-13`). A printed bound (`< 1.00`, `at most 1.00`) is checked as an inequality;
  approximations (`~`, `about`) and values with an uncertainty (`±`) can only be leads, as can
  any computation using an operand that was not read with confirmed status.
* **Recomputed statistics.** Reported tests such as `t(12) = 2.31, p = .040` are recomputed
  from the statistic and its degrees of freedom (t, F, χ², r, z; one-tailed only when the text
  says so). A p value outside the range the rounded statistic allows is minor; a reversed
  significance at 0.05 is major. Rows labelled SD are checked against the sample and the
  population standard deviation of the rows above them.
* **Identities between printed values.** Some quantities fix others: F1 = 2PR/(P+R) and
  Dice = 2·IoU/(1+IoU) for one confusion matrix (averaged scores are skipped, since they do not
  obey these), TDEV = τ·MDEV/√3 (one unit factor shared by the table), and a run summary's
  mean lies between its best and worst, with a zero standard deviation exactly when best =
  worst. Average-rank rows of k methods sum to k(k+1)/2. All of these are checked within the
  printed precision, scientific notation included; agents can run the same checks with
  `check_identity`.
* **Confusion matrices.** A table whose caption says "confusion matrix" and whose rows and
  columns name the same classes is read as counts: per-class recall and precision (true classes
  in rows or in columns) and overall accuracy are recomputed and compared with the scores
  printed beside it. Normalised matrices (rows summing to 100 or 1) have lost the class sizes
  and are not tested.
* **Domain bounds.** Besides range checks, some domain rules recompute a formula: a qubit QKD
  secret key rate cannot exceed sifted rate × (1 − h(QBER)) (skipped for continuous-variable,
  device-independent and high-dimensional protocols), and with Cu Kα radiation some stated
  diffraction angle 2θ must give a stated d-spacing by Bragg's law (skipped when another
  target, synchrotron, neutron or electron diffraction is named). Each mismatch is minor.
* **Bitmap plots.** Plots embedded as images are digitised per colour: solid and hollow markers
  (rings and open squares are filled before the marker test), bars, and line-only series (the
  median ink row of each column; a colour with two separate branches is not traced). Open axes
  without a full frame are read like framed ones.
* **Plots with one axis.** A plot drawn with only an x axis (spectra with a bare baseline) or
  only a y axis is still extracted when the axis line carries at least three ticks. Its curves
  have status `x_only` (y is a page height in arbitrary units) or `y_only`, and are not used in
  cross-paper curve comparison. A curve point can be checked against the rendered page with
  `paperaudit.extract.verify.verify_point` (ink present where the vector path says it is).
* **Rank and share columns.** A "Rank" column must follow the order of another column of the
  table (ties may share the minimum or the average rank), and a share/percentage column must be
  another column divided by its total; the column and rule are inferred from the rows, and rows
  breaking the rule the others follow are minor. No rule found means not tested.
* **Unit conversions.** A value printed with a conversion in parentheses ("250 MPa (36.3 ksi)",
  "0.5 in (12.7 mm)", "100 °C (212 °F)") is recomputed from the exact unit definitions; more
  than 3 % off after rounding is minor. A stated XPS C 1s charge reference outside
  284.0–285.5 eV is minor too, since it shifts every binding energy.
* **One figure, several descriptions.** A figure's caption, the sentences citing it, its own
  legend (text printed inside the figure) and the methods section can each state the material,
  temperature or distance. Disagreement between caption and citing text or legend is reported,
  as is a material grade that appears only in a caption while the methods name other grades.
* **Copied baselines.** Baseline numbers found in the cited paper's table are plain disclosed
  reuse, unless the paper says the baselines were re-run (`copied_claimed_rerun`, major) or the
  two tables' captions state different settings such as another dataset or temperature
  (`protocol_mismatch`, minor).
* **Shifted copies of a trace.** When one dense curve equals another shifted in time, the
  report gives the correlation of their high-frequency residuals and how often the two turn
  (local maxima and minima of the noise) at the same moment, each with a shuffled control.
* **Data nature.** Each table value and each curve in the ledger records whether the paper
  calls it measured, simulated, fitted, derived or cited, from its own labels and caption
  ("measured (symbols) and simulated (lines)" gives markers and lines different natures);
  `unknown` when the paper does not say.
* **Hidden text.** Text a reader cannot see (white, or under 1.5 pt) is listed for agents
  (`invisible_text`), and reported when it addresses reviewers or AI tools.
* **Comparing evidence.** In `paperaudit ui`, a finding with two evidence crops has a compare
  view: side by side, flicker (hover to alternate) and a pixel difference. The run page has a
  re-run button that audits the same PDF again (agent off) so your decisions take effect.
* **Images that are not compared.** Inline maths set as small images, slices of a figure cut
  into strips, copies drawn again on an over-printed page and copies placed on a neighbouring
  page are recorded with their role (`glyph`, `strip`, `overprint`, `page_spill`) and left out
  of image comparison. Figures sliced into strips are therefore not checked for reuse (a known
  limit). Several copies of one picture are reported as one group. A panel found again inside
  another figure comes with a registration image (`registration/panel_NNN.png` in the run
  folder): the panel, the other panel aligned onto it, and their difference. Scale bars, their
  labels and panel letters (small pure black or white marks near a panel's edges) are masked
  before matching, so two fields of view with the same scale bar do not match.
* **Status** `candidate` means "look at this". Only a person moves a finding to
  `confirmed_inconsistency` or `explained_benign`.

## 7. Ethics and limits

* The tool finds inconsistencies. It does not detect fraud and reports no fraud probability. Most
  inconsistencies are honest errors; ask the authors first, politely, with the evidence.
* Keep case material private. Do not publish names together with unconfirmed findings.
* Respect licences: fetch only open copies, keep PDFs out of shared repositories, and quote briefly.
* Extraction can be wrong. Check every cited value against the page crop before you rely on it.

## 8. Evaluation

* `paperaudit bench ...` measures table extraction against gold tables kept outside the repository.
* `paperaudit evalset public OUT.yaml --type correction` builds a set of openly licensed papers
  with public correction notices from Crossref. A person fills in what each notice corrected;
  the score is how many of those items the audit flagged.
* `paperaudit evalset blind MANIFEST OUT --salt S` and `paperaudit evalset score RUNS KEY` run a
  blind evaluation on papers not used to design rules, reporting false positives on known-negative
  papers, the share of candidates reviewers confirmed, and time per paper.

* `paperaudit bench inject [--hard]` plants one known error in each synthetic paper (ten
  types) next to clean papers and reports detection and false positives.
* `paperaudit bench realtables PDF…` plants errors (a duplicated row, a wrong Average row)
  in tables extracted from your own PDFs — in copies of the tables, not in the files — and
  reports what the detectors caught, what they could not test, and findings on the clean
  variants. Nothing from the PDFs is written anywhere.
* `paperaudit bench realcurves PDF…` does the same for curves: a copied, a rescaled
  (2.5·y + 1) and a shifted copy of real extracted curves are added to the paper's curve list
  and the bench counts how many `dup.curves` finds, and how many papers' own curves already give
  a finding.
* `paperaudit costs RUNS_OR_FOLDER` lists per-detector time, candidates and review outcomes, and
  notes detectors that never ran (with the logged reason): their silence is not a pass.

## 9. Architecture in brief

```
PDF → layout → tables / numbers (Decimal + raw string + precision) → curves (vector, raster)
    → optional LLM understanding (claims, labels, vision second path, method questions)
    → T0 detectors (arithmetic, domains, duplication, generation signatures, text vs tables,
      identity, physics rules, hidden instructions) → adjudicator rules → ledger (SQLite)
    → REPORT.md / report.json / evidence crops
case: main + SI + cited sources (one hop) → provenance checks → needs.md
investigate: triggers → related authors/papers (human gates) → fingerprints → deep audit of matches
```

Every detector is a plugin with known-positive and known-negative fixtures and reports
`n_tested`, the number of records it actually checked.
