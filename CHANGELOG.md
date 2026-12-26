# Changelog

## [Unreleased]

### Added
- Library-wide fingerprint index (`set run --library`, `PAPERAUDIT_LIBRARY`): table rows, rare
  numbers and pixel-identical images of papers audited before; matches are leads.
- Detectors and rules: `recompute.confusion` (confusion-matrix scores), `recompute.rank_percent`
  (rank and share columns), `domain.unit_conversion` (parenthetical unit conversions, XPS C 1s
  reference); domain bounds for the QKD key fraction (1 − h(QBER)), CV-QKD excess noise, Bragg's
  law with Cu Kα, Redhead TDS, measurement noise floors; rule-engine `when` conditions and
  Celsius offsets.
- Identity facts from figure legends and the methods section; copied baselines split into
  `copied_claimed_rerun` and `protocol_mismatch`; rows attributed to a cited work in the text.
- Extraction: sliced figures reassembled, scaled reprints removed, stacked super/subscript
  errors, single-axis plots (`x_only` / `y_only`), hollow markers and line-only series in
  bitmap plots, curve data nature (ledger schema v2 with migration), curve-point verification
  against the rendered page, optional Docling second path (`PAPERAUDIT_DOCLING=1`).
- Open-access chain: Unpaywall → arXiv → Europe PMC → CC-licensed publisher PDF via Crossref;
  preprint fetched and compared with the published version (`version_diff.md`).
- Candidate ranking by shared sample / material / dataset in titles and abstracts.
- Panel-reuse registration images; scale bars and labels masked before matching.
- Model budget: `PAPERAUDIT_MAX_TOKENS`, `PAPERAUDIT_MAX_COST`.
- Benches: `bench realtables`, `bench realcurves` (errors planted in tables and curves
  extracted from your own PDFs).
- English translation of the design document (`docs/design.en.md`).
- **Agent-led investigation in two tiers** (`set run`, and `run` for a single paper): every
  paper gets the deterministic baseline plus an agent screen; deterministic escalation rules
  (seed, baseline on a main result, cross-paper matches, screen issues, relation to the seed)
  choose deep investigations; a refuter answers each deep issue. No random sampling.
  Modes: `--agent hosted` (writes `AGENT_TODO.md` for Claude Code/Codex), `api`, `off`.
- Agent toolbox (`agent/tools.py`): chunked page/table/curve reading, page images for models
  that see them, compute, value/curve/identity search, compare_values and fit (both leads),
  library papers, file requests; an injection notice in every prompt.
- Evidence gate (`agent/evidence.py`): quotes verified in the paper; printed values bound to
  the paper (ledger cell or complete number, read with the extractor's parser; bounds checked
  as inequalities, approximations and uncertainties as leads; every operand confirmed);
  numbers recomputed by code; severity capped by the evidence; no verdict wording.
- Coverage measured from delivered content: a pass is complete only when every page and every
  table was read in full by the current generation of the pass; one gate for hosted and API.
- Group-level synthesis: relations with provenance, per-paper outcomes, people and identity
  dimensions, clean-streak stop rule; `CORPUS.json` (schema `paperaudit.corpus/1`).
- Cross-paper: reordered/edited row matches, shared rare numbers beyond chance, shifted curve
  copies, SI/preprint families, disclosed and shared-baseline reuse.
- Detectors: `consistency.text_direction` (directional statements vs cited tables),
  `recompute.change_columns` (difference / % change / ratio columns), repeated row blocks in
  `dup.table_rows`, endpoint outliers in `pattern.sequence`, derived quantities in
  `consistency.text_vs_source`.
- Extraction: decimal-comma tables, bare powers of ten (`10^-13`, `10**-13`), flattened
  exponents noted, axis multipliers (`×10³`, `1e-3`) on linear axes.
- `run --strict-doi` / `PAPERAUDIT_STRICT_DOI=1`: a report citing a DOI found neither in the
  paper nor in fetched metadata fails to build.
- LLM token/cost records (`llm_usage.jsonl`, prices only from `PAPERAUDIT_PRICES`), audit
  events for rejected/capped/contested issues, ledger schema version (`PRAGMA user_version`).
- Benchmarks: `bench sets` (and `--hard`), `bench agent` (verification battery, escalation
  routing, group level), api-mode dry runs with a scripted provider.

- `consistency.stat_tests`: reported t, F, χ², r and z tests recomputed from their degrees of
  freedom over the rounding of the statistic (standard library only); a reversed significance
  at 0.05 is major. SD rows recomputed under sample and population definitions
  (`recompute.derived`). Rescaled copies of noisy curves (`dup.curves_intra`). Invisible
  (white or sub-1.5 pt) text that addresses reviewers or AI tools (`text.hidden_text`), and an
  `invisible_text` agent tool.
- `pattern.formula_fit`: measured columns that lie exactly on a line or parabola of their
  axis column within printed rounding (computed/nominal headers are benign).
- Image roles by placed size and position: `glyph` (inline maths images), `strip` (slices of
  a sliced figure), `overprint` (an image redrawn on an over-printed page), `page_spill` (a
  copy placed at the same position on the neighbouring page); none is compared. Repeated
  images are reported as one group per root cause.
- Identities checked within printed precision: `domain.run_statistics` (mean/median between
  best and worst, std ≥ 0, zero std exactly when best = worst, average-rank rows summing to
  k(k+1)/2), `domain.tdev_mdev` (TDEV = τ·MDEV/√3 up to one unit factor), `recompute.f1_dice`
  (F1 = 2PR/(P+R), Dice = 2J/(1+J); averaged scores skipped); a `check_identity` agent tool.
- Code audit reads R and MATLAB; Python leakage inside cross-validation loops.
- Author-year reference lists and citations ("Surname et al. (2020)") for the provenance hop.
- `review walk` (one finding at a time), `REPORT.zh.md`, a compare view (side by side,
  flicker, pixel difference) and a re-run button in `paperaudit ui`; `costs` over a folder of
  runs with notes for detectors that never ran; `CORPUS.md` lists checks that ran on no paper.
- `bench inject`: 10 error types (adds SD rows, statistical tests, change columns, exact-fit
  series, F1, run summaries).

### Changed
- Language models no longer only propose: agents investigate, and deterministic code verifies
  every piece of evidence they report (rules.yaml caps severity; no misconduct verdicts).
- Round settings (1500, 0.2500) are no longer rare numbers in cross-paper matching.

### Fixed
- Found on real papers: same-size images decoded to the first one's pixels; over-printed
  review copies (text and images drawn two or three times) produced hundreds of findings;
  thin-space digit groups (`1.378 731`) split numbers; duplicated table or figure labels
  aborted a run on the ledger key; flattened tables of number pairs passed as prose.
- Defects found by an independent blind run: image self-comparison, polar grids off the origin,
  agreement counted as support, quotes with lost spaces.
- Numbers in scientific notation: text numbers got a last-place unit of 1e-10 from counting
  characters (so `9.4 × 10^-13` matched any small value), p values like `3 × 10^-4` were not
  matched at all, and grid/sequence detectors ignored the exponent of a cell's unit.
- UI POSTs from another origin are refused.
- Stale agent passes are rerun when inputs, prompts or tool code change (content-based keys).

## [0.1.0] - 2026-12-18

First public release (alpha). Everything below "Unreleased" in earlier notes is included.

### Added
- Vision second path for tables (api: Anthropic/OpenAI images; agent-hosted: task images):
  cells where it disagrees with the text layer become extraction-uncertain.
- Shifted-copy detection for dense curves (detrended residual correlation on fixed windows with
  unshifted and shuffled controls); `paperaudit refit` (with leave-one-out sensitivity) and
  `paperaudit external` (comparison with sourced reference points).
- `paperaudit repo`: static audit of a paper's code (test-split leakage, results typed as
  literals in plotting code, unseeded randomness; an inaccessible repository is a finding).
- PubPeer search links in `needs.md`, `paperaudit pubpeer` for counts recorded by hand (no
  scraping; PubPeer's API is keyed).
- Evaluation: `paperaudit evalset public` (openly licensed works with Crossref correction or
  retraction notices), `evalset blind` / `evalset score` (known-negative false positives,
  confirm rate, time; no fraud-detection rate).
- Ledger holds images and identity facts; version relations and number diffs between versions;
  OCR second path (`paperaudit verify`); per-detector cost/yield (`paperaudit costs`);
  domain rules for materials, quantum optics and video/display; method-review proposals.
- English user guide (`docs/user_guide.md`).

### Changed
- Pushing a `v*` tag builds the package and attaches it to the GitHub Release; PyPI/TestPyPI
  publishing is a manual workflow dispatch once a trusted publisher is configured.

## Earlier unreleased work

### Changed
- PDF stack is pdfplumber / pdfminer.six (MIT) and pypdfium2 (Apache-2.0/BSD-3) instead of
  PyMuPDF, which is AGPL-licensed and would impose copyleft terms on an MIT project.

### Added
- `paperaudit bench inject [--hard]`: synthetic papers with one known injected error each
  (summary row, out-of-domain value, duplicated row, impossible statistics) plus clean papers;
  reports detection per type and false positives. A word row directly above numeric rows is now
  kept in the table region (narrow tables were cut off at their header).
- Refuter role (another model family in api mode) that can only contest findings; stable
  finding ids; `paperaudit review list/decide` with decisions re-applied on every run; root
  causes and a direction count per root cause in the report.
- `paperaudit investigate authors / candidates / fetch`: seed authors → human confirmation →
  ranked candidate works with same-person tiers and reasons → human selection (budget) → open
  copies into `corpus/`, expansion edges logged with triggers.
- `consistency.text_vs_tables` v1: a text number equal to a recomputed summary marks the
  printed summary as a probable misprint (benign evidence); claim numbers found in no table are
  flagged for review.
- Paper sets (`paperaudit set add/run`): each paper audited, then compared pairwise (table rows,
  rare numbers, calibrated curves) with P questions answered from citations and labels, and a
  recurrence table (detectors with hits in ≥2 papers are marked R) in `CORPUS.md`.
- One-hop provenance in `paperaudit case run`: numbered reference lists, citation markers in
  table rows/columns, cited papers from `inbox/` (matched by DOI or title) or an open copy
  (Unpaywall), baseline numbers looked up in the cited tables: copied / misassigned_rows /
  partial / not_found; `needs.md` lists what is missing.
- LLM layer: providers (Anthropic, OpenAI and compatible servers, fake), prompt-hash cache,
  one task protocol for `api` and `agent-hosted` modes (`paperaudit tasks list/show/submit`),
  verbatim-quote check. Claim card and table semantics are proposals: they only fill labels
  the rules left empty and the findings that depend on them require human review.
- Adjudicator: rules.yaml rules mapped to named functions, applied to every finding.
- `paperaudit case run` and `paperaudit run --llm …`.
- `extract.curves` (EXT-07): vector plot boxes, major ticks, tick labels (powers of ten with
  superscripts), linear/log calibration with residuals; line series (segment joining, clipped
  lines, lines exported as filled outlines), markers (shape groups, triangle centre convention
  chosen against the line vertices), bar charts (value at the bar end; categorical x leaves
  only y calibrated), error bars, legend and grid removal; tick labels drawn as
  glyph outlines are read by OCR (optional `ocr` extra, ≥3 labels required). Curves go to
  `curves.json` and the ledger; the report lists figures, panels and axis calibration.
- Detector `dup.curves_intra`: calibrated curves that carry the same points in different panels
  or figures.
- End-to-end single-paper slice: `paperaudit run PDF` writes `ledger.sqlite`, `tables.json`,
  `findings.json`, `logs/audit_run.jsonl`, evidence crops with the anchored cells outlined, and
  `report/REPORT.md` (coverage table, open findings with direction tags, explained findings,
  extraction notes; intent assessment left empty).
- Table cells become ledger values with metric (column, row, or caption if units agree), method
  and own-method flag (`extract.table_values`).
- Detectors `recompute.derived` (Average/Mean/Total rows and columns, interval arithmetic,
  median / geometric-mean / all-rows / truncation alternatives), `stats.constraints`
  (min ≤ mean ≤ max, SD bound), `dup.table_rows` (identical numeric rows/columns);
  `range.metric_domain` now runs on table cells and treats a column that is mostly out of domain
  as a wrong label.
- Tables: second header line under a rule ("BD-rate (%)  BD-PSNR (dB)"), spanning labels assigned
  by repetition of the row below/above, partial (cmidrule) rules ignored for header detection,
  columns defined only by value rows; captions: rows with tabular spacing are not prose.
- Issue templates (bug, false positive/negative, detector proposal), PR template,
  SECURITY.md, CODE_OF_CONDUCT.md, AGENTS.md / CLAUDE.md for coding agents.
- Private regression harness (`PAPERAUDIT_PRIVATE_FIXTURES`, `docs/private_fixtures.md`).
- mypy in CI and pre-commit; release workflow with PyPI trusted publishing.
- `extract.captions`: caption detection (punctuation, bold or upper-case labels; sentences such as
  "Fig. 4 shows" are mentions), caption text with continuation lines, figure/table region
  estimation with recorded basis, panel letters, equation numbers, supplementary and Roman labels,
  in-text mention index. `PdfDocument.graphics()` exposes lines, rects, curves and images.
- `extract.tables`: table reconstruction inside located regions — columns from the projection of
  data rows, phrase-based spanning headers (`Dataset 1 / PSNR`), raw/parsed/precision/bbox per
  cell, empty and text cells, `extraction_uncertain` for multi-value cells and straddling words,
  split sign glyphs joined with a note, footnotes, continued tables across pages.
- `extract.images`: image objects via pypdfium2 with decoded-pixel sha256, 64-bit DCT perceptual
  hashes in eight orientations, roles (logo = same pixels at the same position on most pages;
  decorative; content), weak photo/chart hint with raw features, figure association, and
  candidate duplicate pairs (exact, rescaled, mirrored/rotated).
- `eval.extract_bench` and `paperaudit bench extract`: scores table extraction against a gold set
  kept outside the repository (`PAPERAUDIT_GOLD`); headline metric `confident_wrong` (a different
  number reported with status ok), plus correct/uncertain/missing numbers, text cells, detection
  and shape agreement.
- Extraction fixes driven by the private gold set (each with a synthetic regression test):
  sub/superscripts attached to their line; rules (lines, thin rects, flat curves) mark the header
  end and table body; full-width tables whose cells leave the gutter empty; caption continuation
  found by geometry; script-aware cells (asymmetric uncertainties ignored with a note); split
  signs and letter-spaced decimal points joined; vertically merged text cells shared; group labels
  filled down (never value cells); duplicate captions resolved by caption-likeness; words outside
  the visible page ignored with a note; word gaps relative to font size.
- Safety gates: a header with more cells than detected columns, or many fragment rows, marks all
  values of the table `extraction_uncertain`.
- `acquire.http`: stdlib HTTP client with on-disk cache doubling as record/replay store
  (online/offline/refresh), secrets stripped from cache keys and files, retries with Retry-After.
- `acquire.metadata`: Crossref and OpenAlex clients, DOI/ORCID normalisation, defensive parsing,
  conservative merge that attaches OpenAlex author ids only when the person agrees.
- Tests run offline by default; `live` tests run in a separate weekly/manual workflow.
- `extract.pdf`: PDF loading (pdfplumber), word boxes in top-left point coordinates with 1-based
  pages, deterministic page rendering (pypdfium2, `p0001@144dpi.png`), text-layer quality checks.
- `extract.layout`: two-column detection with gap-aware gutter search, column-by-column reading
  order split at full-width lines, running header/footer/watermark removal, duplicate text layer
  detection and character-level de-duplication, repeated image streams (logos).
- Design document (`docs/design.md`).
- Repository scaffold: package layout, configuration files, CLI skeleton, CI.
- Data models for findings, detector runs, anchors and expansion edges.
- Detector plugin interface and registry.
- `extract.numparse`: robust number parser for PDF-extracted text (Unicode minus, spaced exponents, ×10ⁿ forms, attached units, thousands separators, ±, ranges) with display-precision intervals.
- `range.metric_domain` T0 detector.
- Case directory initialisation and SQLite ledger schema.
- Task backlog (`docs/tasks.yaml`, 103 tasks across 7 milestones), generated `docs/TASKS.md`,
  validation test, and `scripts/bootstrap_github.py` to create labels, milestones and issues.
