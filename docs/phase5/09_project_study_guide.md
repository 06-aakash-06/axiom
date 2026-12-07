# 09 Project technical study guide

This guide teaches Axiom concept-by-concept from intuition to implementation, grounded in actual project data and code. For the file/line-level map, see [10_codebase_walkthrough.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/10_codebase_walkthrough.md).

---

## Module 1 — Economic fundamentals

### What CPI actually measures (and does not measure)
- **CPI Index (`base 2024 = 100`):** Measures *percentage change in retail prices over time* relative to a household's 2024 reference basket (`January–December 2024 = 100`, using predominantly HCES 2023–24 expenditure weights).
  - *Example:* October 2026 All India Combined General CPI = `110.05` (about 10.05% higher than the 2024 average). Tamil Nadu = `111.01`.
  - *Common trap:* Comparing `111.01` vs `110.05` does **not** mean Tamil Nadu is more expensive in absolute rupees than All India—each geography has its own 2024=100 reference and local expenditure basket (`CPI38`). Nor does `110.05` mean prices rose 110.05% in October (`CPI41`).
- **YoY Inflation vs MoM Change:**
  - **YoY (`yoy_percent`):** `100 × (I_t / I_{t-12} - 1)`. October 2026 All India Combined General = `6.09%`.
  - **MoM:** `100 × (I_t / I_{t-1} - 1)`. October (`110.05`) over September (`109.49`) is `~0.51%`. In contrast, the *change in YoY rate* from September (`5.54%`) to October (`6.09%`) is `+0.55` percentage points. Saying "monthly inflation rose" is ambiguous (`CPI30`).
- **Expenditure Weights & Aggregation:**
  - India's CPI follows an India-adapted COICOP 2018 tree: `General` → `12 Divisions` (`01`..`12`) → `Groups` (`01.1`) → `Classes` → `Sub-classes` → `Items` (up to 358 items).
  - Higher-level indices use a **Young (modified Laspeyres) weighted arithmetic mean**: `Σ(w_i × I_i) / Σ(w_i)`. All children must form a **disjoint, complete partition** whose positive weights close to the parent weight (`±1e-9`).
- **CFPI vs Food and Beverages:**
  - **Division `01` (Food and beverages):** October 2026 index `112.78`, YoY `8.51%`, weight `36.75%` of All India Combined basket.
  - **CFPI (Consumer Food Price Index):** Official food inflation headline in MoSPI press releases: October 2026 index `113.23`, YoY `8.94%`.
  - **Group `01.1` (Food):** Numerically matches CFPI (`113.23`, `8.94%`) at display precision in October 2026, yet CFPI is a separately published release series with its own scope (`CPI14`, `CPI15`). Never silently swap Division `01` (`8.51%`) for CFPI (`8.94%`).
- **Inflation Contribution (Accounting Decomposition):**
  - Division `i`'s percentage-point contribution to parent YoY inflation is:
    `100 × w_i × (I_{i,t} - I_{i,t-12}) / Σ_j (w_j × I_{j,t-12})`
  - Note the denominator is the **year-ago weighted index sum** (effective lag share `w_i × I_{i,t-12} / Σ_j(w_j × I_{j,t-12})`). Because the denominator changes each month, `contribution_change` between September (`2.713814` pp) and October (`3.131797` pp) = `+0.417983` pp uses each month's own `t-12` denominator.
  - *Example:* In October 2026, Tamil Nadu (`7.29%`) exceeded All India (`6.09%`) by `1.20` pp. Summing the 12 division-contribution differences yields `1.201568` pp, with Food & beverages accounting for `0.572224` pp and a `-0.001568` pp rounding residual. This is **accounting**, not causation.
- **Provisional vs Final & Publication Precision:**
  - MoSPI marks the newest month **provisional** and finalizes it in the next month's release. August 2026 Combined General YoY revised from **4.82% (provisional, Sep 14 release)** to **4.83% (final, Oct 12 release)** while its displayed index stayed `108.74`. September stayed `109.49` / `5.54%`. October was provisional (`Nov 12` release) at the Dec 4 snapshot.
  - **Current series** (Jan 2025–Oct 2026) prints indices to **hundredths (`0.01`)** (`±0.005` rounding half-width). Using displayed `110.05` and `103.74` gives `6.0825%`, whereas published `6.09%` was computed from unrounded internal indices—still inside the `0.01`-precision interval `[6.072582%, 6.092447%]`.
  - **Linked Back series** (Jan 2013–Dec 2024, national General only, linked from 2012-base via geometric overlap ratios Rural `0.5222`, Urban `0.5320`, Combined `0.5267`) prints indices to **tenths (`0.1`)** (`±0.05` half-width), while YoY rates are printed to `0.01`. For Jan 2022 (`87.3` over `82.3`), `87.3/82.3 - 1 = 6.075%`, whereas published YoY is `6.01%`. Under `±0.005` precision (`[6.063%, 6.088%]`), `6.01%` fails! Under `±0.05` tenths precision (`[5.950%, 6.201%]`), `6.01%` reconciles cleanly!

---

## Module 2 — Data architecture

```text
eSankhyiki API (.json.gz + .http.json sidecar) ──┐
MoSPI PDFs/HTML (pdftotext -layout)            ──┼─▶ scripts/prepare.py ─▶ data/processed/cpi.sqlite (278 MB)
Official Annex 5.3 Weights Workbook (.xlsx)    ──┘     (immutable read-only mode at runtime)
```

- **Exact storage (`cpi.sqlite`):**
  - `observation` (1,514,120 rows: `1,513,688` Current + `432` Back): stores `index_centi` and `yoy_centi` as exact **integer hundredths** (`11005` for `110.05`), `weight_text` as exact decimal strings, `page_id` + `source_row` linking every row back to its raw gzipped API JSON page.
  - `source_page` (353 pages): stores `raw_path`, `request_url`, `retrieved_at`, `sha256` of decompressed JSON bytes.
  - `category`: COICOP hierarchy (`code`, `level`, `label`, `parent_code`).
  - `release_observation` & `release_status_evidence`: as-issued provisional/final rows parsed from the 10 Feb–Oct 2026 releases (`published_on`, `status`, `document`, `pdf_page`, `section`).
  - `cpi` view: joins `observation`, `category`, `source_page`, `release_status_evidence`.
- **Integrity:** Runtime opens SQLite with `?mode=ro&immutable=1` (`src/discovery/fixtures.py`), and `contracts.snapshot_digest()` pins `sha256(cpi.sqlite) = 21d3c577...`.

---

## Module 3 — Discovery and applicability refinement

### Part A: Bounded formula discovery (`src/discovery/`)
1. **Typed grammar (`expressions.py`, `grammar.py`):** Candidate expressions are trees (`Expr`) over typed `scalar` / `vector` / `boolean` values with `Interval` arithmetic (`[x - half, x + half]`). Disjoint predicted vs target intervals falsify a candidate.
2. **Staged search (`search.py`):** `race()` starts at `tier=0` (simple lags 1, 3 or unweighted reductions). When all candidates in a tier hit counterexamples, `refine()` expands to `tier=1, 2` (lag 12, weighted means) and replays prior exposed cases.
3. **Targeted vs random selection:** `select()` ranks candidate probe cases (without peeking at labels `y`) by how many surviving candidate pairs have **disjoint prediction intervals**. On primary CPI tasks both tied (`40/40`, ~3 labels); on a synthetic rare-counterexample control (only 6/240 informative rows), targeted won `39/40` vs `9/40`.

### Part B: Applicability repair walkthrough (`src/axiom/scope.py`)
```text
Broad V1/V2 rule (0.01 precision) ──▶ Jan 2022 Back case (87.3, 82.3, pub=6.01%)
  └─▶ Interval under ±0.005: [6.063%, 6.088%] -> 6.01% OUTSIDE (gap > 0) -> "outside_rounding"!
      └─▶ candidates() sees basis_hint=="linked_index_tenths":
            Option 1: exclude_stratum("Back")       -> 132/240 valid (loses 108 Back cases!)
            Option 2: precision_by_series("series") -> 240/240 valid, 210/210 invalid rejected!
      └─▶ Staged as axiom:cpi-rate-reconciliation@3 (pending human review + methodology evidence)
```
- **Why explicit guards still matter (Weight-Scaling Control):** Multiplying every child weight by `2` leaves `Σ(2w_i I_i)/Σ(2w_i)` unchanged! The primary learner dropped `require_weights` because single-weight corruptions failed numerically anyway. Only adding explicit source-defined closure checks (`abs(sum(weights) - parent_weight) <= 1e-9`) caught all `24/24` uniform-scaling faults.

---

## Module 4 — Ontology, knowledge graph, and review workflow

**Key separation:** Numerical facts live in **SQLite** (`cpi.sqlite`); governed statistical rules, predicates, evidence links, and review decisions live in the **versioned JSONL registry** (`.axiom/reviews.jsonl` or sandbox ledger).

- **Rule Spec Anatomy (`proposals.json`):** `id` + `version` (e.g. `axiom:cpi-rate-reconciliation@3`), `operation`, `expression`, `types`, `policy` (`precision`, `guards`, `exclude`, `reject`), `evidence` (pinned PDFs/URLs/SHA-256s), `known_counterexamples`, `supersedes_if_approved`, `snapshot_sha256`.
- **Append-only Hash-Chained Ledger (`registry.py`):** Every `stage`, `approve`, `reject`, `restore` event records `sequence`, `prev` hash, `namespace` (`operational` vs `sandbox`), OS `reviewer` (`pwd.getpwuid(os.getuid())`), and SHA-256 `hash`. Locked with `fcntl.flock` and `0600` UID checks.
- **How Ontology Changes Runtime:**
  - `capabilities.describe(registry, "yoy", "Back")` inspects `registry.resolve("yoy")`. Under `@2` (`exclude: ["Back"]`), `available=False`; under `@3` (`precision: "series"`), `available=True`.
  - **Lightweight Knowledge Graph (`graph.py`):** `rule_graph()` projects RDF-like triples `(rule, connects_concept, concept)`, `(rule, requires, guard)`, `(rule, cites, url)`, `(rule, review_event, hash)`, and SQLite COICOP `child_of` edges on demand. `traverse()` runs BFS over the documented RBI/PPAC oil-transmission edges and collects every `missing` list to enforce causal abstention (`estimate: None`).

---

## Module 5 — Investigation architecture

- **Deterministic default (`planner.py`):**
  1. `understand(question, anchor_year)` extracts geography, sector, category, series, periods, measure, and checks safety patterns → produces `(options, unsafe, prompt, missing)`.
  2. `execute()` runs typed tools (`fact`, `contrast`, `yoy`, `contribution`, `contribution_change`, `partition_gap`, `revision`, `availability`, `food_pair`, `concept`, `rule`, `mechanism`), attaching verified claims.
  3. On `yoy` failure (e.g. V2 active on Back), deterministic planner can fall back to `fact` (`status="partial"`) or on `revision` failure fall back to `availability` (`status="abstained"`, listing what editions exist).
- **Optional Bounded LLM Planner (`budget=3`):** Receives `{question, actions: menu, last_failure}` and picks **one action name** from a strict JSON enum (`[*names, "clarify", "abstain"]`). **Never** supplies numbers, SQL, or Python.
- **Why tested local 3B–7B models underperformed:** In Phase 2 (`0/16` exact formulas), Phase 3 (`3/10` diagnoses vs `10/10` deterministic), Phase 4 (`6/10` Qwen vs `7/10` deterministic), and Phase 5A open-ended investigation (failing to populate non-enum geography/period arguments and misattributing verified All India numbers to Kerala/Chandigarh), small local models struggled with exact statistical scope discipline and multi-step parameter binding.

---

## Module 6 — Verification and knowledge impact analysis

- **Schema-v2 Evidence Record (`runtime.py`):** Bundles `snapshot_sha256`, `claim`, `rule` (version + review event hash + mode), `operands` (exact SQLite row IDs, raw file paths, SHA-256s, row offsets), `documents`, `result`, `applicability` witness, and `precision_limitation`.
- **Independent Verifier (`verifier.py`):**
  1. Re-queries `inputs(Plan)` from SQLite and checks operands weren't altered or reordered.
  2. Checks `snapshot_sha256` and `checked_bytes()` SHA-256 of every raw `.json.gz` / `.pdf` file.
  3. `raw_check()` decompresses the raw API `.json.gz` or runs `pdftotext` on the archived PDF to verify every operand matches the raw government source byte-for-byte.
  4. Recomputes the exact result using `fractions.Fraction` (`Decimal` only for final 6-decimal formatting) and checks rule version + approval event.
- **Current vs Historical Replay (`mode="current"` vs `mode="historical"`):**
  - `current` checks the *presently active* rule in the ledger. If `@3` was rolled back to `@2`, a previously valid Back `@3` claim fails `current` verification (`Reviewed rule scope excludes this series`).
  - `historical` calls `registry.historical(op, event_hash)` to re-verify the claim against the *pinned approval event* that was active when it was issued—so historical reproducibility passes!
- **Impact Analysis (`impact.py`):** `ClaimStore` indexes claims by reverse dependency keys (`rule:...`, `publication_family:...`, `snapshot:...`, `document:...`). An explicit rule or publication event classifies impacted claims into `unaffected`, `historical_claim_preserved`, `revalidated_without_change`, `revalidated_with_changed_result`, or `no_longer_supported` **without mutating original records**.

---

## Module 7 — Evaluation and research methodology

- **Splits & Isolation:** Phase 2 blocked dev (`2026-01..07`, geo `1..25`) vs test (`2026-08..10`, geo `26..37`) with SHA-256 `split_manifest.json`. Phase 3 froze 450 applicability cases (`policy_lock.json`). Phase 4 froze 10 holdout questions (`holdout.sha256`) before implementation.
- **Baselines & Ablations:**
  - *Baselines:* Schema-only, Schema+methodology, Random vs Targeted selection, Informed static policy, Conventional deterministic (Phase 3 router), Conventional LLM (without capability preview).
  - *Targeted Controls / Ablations:* Synthetic rare-counterexample control, uniform weight-doubling stress test, 4 tampering controls, 1-action budget ablation (loses availability follow-up on missing Oct final), metadata-guard ablation (swapped Tamil Nadu/India operand passes raw arithmetic without `contracts.metadata()`).
- **What each experiment does (and does not) establish:** Separates *correctness*, *coverage*, and *safety*; acknowledges benchmark leakage in the 51-item dev set; avoids claiming superiority over informed static baselines or production human-effort savings not yet measured.
