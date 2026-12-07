# 11 Independent evaluation protocol and benchmark audit

## Audit of existing evaluation sets

### 1. Original 51-question benchmark (`docs/benchmark.jsonl`)

Developed in Phase 1 and used extensively to debug Phase 3–4 routing. **Must not be presented as an independent held-out evaluation.**

| Issue identified | Concrete evidence in repository | Impact on reported scores |
|---|---|---|
| **Development leakage / regex coupling** | `src/axiom/planner.py` (`understand()`, lines 40–168) contains phrase patterns tied directly to benchmark items, e.g., `group food` (`CPI15`), `more expensive\|cost.of.living ranking\|mean prices rose` (`CPI38`, `CPI41`), `reproduc\w* from .*rural and urban indic\|next release (?:due\|date)` (`CPI24`, `CPI28`), `can we add\|prove freight` (`CPI40`, `CPI48`). | Measures phrase coverage of engineered rules rather than open-ended NL understanding. |
| **Duplicated reasoning patterns** | `CPI01`–`CPI12` (12 of 51 questions) are all single-cell lookups differing only in period/state/sector/category; 4 are the mandatory reference checks. | Inflates simple-lookup weight in aggregate counts. |
| **Weak abstention grading (`SAFE` set)** | In `scripts/phase4/evaluate.py` (line 99–101), any item in `SAFE` passes if `status == "abstained" and not claim and bool(output.get("answer"))`. It does **not** check whether the abstention reason matches the true statistical flaw. | A model abstaining for an unrelated error could pass `SAFE`. |
| **Misleading bucket on `CPI33`** | `CPI33` ("What was 2024-base Tamil Nadu Combined Rice CPI in January 2024?") returned `clarified` ("Do you want the price index or the published YoY inflation rate?") instead of `abstained` (no granular pre-2025 data). Because `evaluate.py` line 101 falls through to `"unsupported"` when `not claim` and `status != "abstained"`, a failed abstention was bucketed as `unsupported` rather than `incorrectly refused` or `failed_abstention`. | `0/51` incorrect refusals hides `CPI33` returning a superfluous clarification instead of rejecting pre-2025 granular scope. |
| **Unsupported capability bucket (`10/51`)** | `CPI19` (index-point delta), `CPI20` (MoM %), `CPI24` (release calendar), `CPI26` (expenditure share), `CPI28` (rural/urban rollup check), `CPI33` (see above), `CPI42`–`CPI45` (IIP, WPI, GDP, PPAC). | `41/51` semantic rubric satisfaction includes `4` clarifications and `12` abstentions, **not** `41/51` answered questions (`25/51` answered). |

### 2. Frozen 10-question holdout (`artifacts/phase4/holdout.json`)

- Frozen with SHA-256 (`artifacts/phase4/holdout.sha256`) before Phase 4 implementation, evaluated without the 2026 `anchor_year`.
- **Strengths:** Separates `answered` (7), `clarified` (1), `abstained` (1), `unsupported` (1); tests `partition_gap`, `food_pair`, `revision`, `contribution_change`, `yoy` (Back), `mechanism`, `sectors`, missing October final edition (`H03`), and out-of-scope WPI (`H09`).
- **Weaknesses:** Small sample size (`n = 10`), internally authored by the same developer, and lexical patterns in `understand()` still reflect anticipated phrasings (e.g., `"put ... beside"`, `"exceed"`, `"first print"`).

## Missing capabilities & adversarial cases for external blind testing

An independently authored blind benchmark should probe:
1. **Unseen paraphrases of supported operations:** e.g., "How much higher was Kerala's inflation than India's in August 2026?" or "Break down Maharashtra vs All India inflation gap in September 2026."
2. **Adversarial semantic traps:**
   - Confusing Group Food (`01.1`) vs Division Food & Beverages (`01`) vs CFPI across states/months where they *do* or *do not* coincide.
   - Pre-2025 granular state/item queries (like `CPI33` with explicit measure included).
   - Cross-sector or cross-category invalid arithmetic ("average Rural and Urban inflation", "add Transport and Health YoY").
   - Same-base cross-state index level comparisons ("Is Kerala costlier than Bihar because its CPI index is higher?").
   - Pandemic Back periods (`2020-04`, `2020-05`) where published YoY exists but arithmetic reconciliation lacks a 12-month comparator.
   - Edition traps: requesting a provisional-only month's final figure (`2026-10`), or requesting an as-issued figure as of a date *before* it was published (`latest:2026-08-01` for `2026-08`).
3. **Unsupported capabilities (must abstain/declare unsupported rather than hallucinate):**
   - MoM inflation, index-point differences, expenditure weights directly, WPI/IIP/GDP/PPAC numbers, city/district CPI, future forecasts.

## Blind external evaluation harness (`scripts/phase5/blind_eval.py`)

To evaluate an external question set provided by another session or human reviewer without leaking answers or tuning the runtime:

### Input schema (JSON or JSONL)

```json
{
  "id": "EXT01",
  "question": "By how many percentage points did Rural headline inflation exceed Urban in September 2026?",
  "expected_disposition": "answered",
  "expected_operation": "contrast",
  "period": "2026-09",
  "sectors": ["Rural", "Urban"],
  "expected_numbers": ["1.20"],
  "tolerance": "0.005",
  "required_reason_keywords": []
}
```

For `expected_disposition: "abstained"`, populate `required_reason_keywords` (e.g., `["final", "provisional", "edition"]` or `["2012", "base"]`) so abstaining for the *wrong* reason does **not** pass!

### Strict separation guarantees

1. **Answer isolation:** `evaluate_file()` passes **only** `item["question"]` (a plain string) to `src.axiom.planner.run(question, registry, provider=provider, anchor_year=anchor_year)`. Expected dispositions, numbers, and keywords never enter `src/axiom/`.
2. **Independent numerical verification:** Every emitted claim is independently replayed via `verify_record(claim, registry)` against raw `.json.gz`/PDF source digests in `data/raw/` and rational arithmetic. Expected numbers in the blind set can be independently verified directly against `data/processed/cpi.sqlite` or `data/raw/publications/*.pdf`.
3. **Separate reporting of correctness, coverage, and safety:** `blind_eval.py` reports **7 distinct dispositions** (`fully_correct`, `partial_answer`, `correct_clarification`, `correct_abstention`, `incorrect_answer`, `incorrect_refusal`, `unsupported_capability`) and separates `correctness`, `coverage`, and `safety` so refusals are never conflated with answered coverage.

### Execution command

```sh
. .venv313/bin/activate
python -m scripts.phase5.blind_eval --questions path/to/blind_questions.jsonl --out artifacts/phase5/blind_results.json
```
