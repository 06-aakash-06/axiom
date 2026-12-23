# Axiom — Final Benchmark & Acceptance Evaluation Report

> **Important methodological note:** The **96.17 / 100** internal rubric score below is an **internal audit metric** (`outputs/evaluations/audit-04b1298-v2/score_audit_v2.py`) computed against frozen conventions, **not** an independently certified accuracy figure. Numerical accuracy, coverage, execution status, completion, external claim verification, historical runs, and fresh runs are all reported separately.

---

## 1. Candidate & Dataset Identity

| Artifact | Identity |
| --- | --- |
| **Frozen historically evaluated candidate** | `04b1298c431d5b4d5442a607a2b842c83d97119b` (Docker image `axiom-sol-final:04b1298`) |
| **Remediated release candidate** | `ab67a3f` (on `codex/final-analytical-remediation`; clean squash published to public `main`) |
| **Frozen CPI snapshot (`cpi.sqlite`)** | SHA-256 `21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a` |
| **Data bundle** | `evaluator-bundle-v2` (562 manifest files, 139 economic source artifacts) |
| **Recommended production model** | `qwen/qwen3.8-27b` via GroqCloud (`curl_exchange`, `strict_schema`, `quota_aware=True`, `temperature=0`, `seed=719`) |
| **Alternative supported Groq models** | `openai/gpt-oss-20b`, `openai/gpt-oss-120b` (via `AXIOM_GROQ_MODEL`) |
| **External research provider** | Tavily Search (bounded allowlist + isolated HTTPS/PDF fetch + `ClaimVerifier`) |

*Data vintage note:* Both the frozen snapshot (`cpi.sqlite`) and archived November 12, 2026 MoSPI release record October 2026 All India Combined `CPI (General)` as **110.05 / 6.09%**. A newer live eSankhyiki API query captured during acceptance returned **110.06 / 6.09%** (other three reference pairs exact: `109.49/5.54%`, `112.78/8.51%`, `111.01/7.29%`). The frozen snapshot is preserved unmodified; the publisher's reason for the `0.01` index-point discrepancy is not established in the inspected artifacts.

---

## 2. Historical Benchmark Results (`04b1298`) vs. Fresh Remediated Run (`ab67a3f`)

All historical scores belong strictly to frozen candidate `04b1298`. Fresh first-attempt live results belong strictly to remediated candidate `ab67a3f` (after diagnosing that the acceptance review's HTTP 403 error code `1010` was Cloudflare WAF blocking `Python-urllib`'s default User-Agent, whereas Axiom's native `curl_exchange` transport connects with HTTP 200).

| Metric | Historical `04b1298` · `qwen/qwen3.8-27b` | Fresh `ab67a3f` · `qwen/qwen3.8-27b` | Historical `04b1298` · `openai/gpt-oss-20b` | Historical `04b1298` · `openai/gpt-oss-120b` *(quota-exhausted)* |
| --- | ---: | ---: | ---: | ---: |
| **Internal rubric mean (/100)** | **96.17** *(audit-v2)* | *Numeric replay verified; rubric not re-run* | 87.83 | 8.33 |
| **Quantitative mean (Q1–Q9, Q12)** | **99.40** | — | 89.40 | 10.00 |
| **Hybrid mean (Q10–Q11)** | **80.00** | — | 80.00 | 0.00 |
| **Returned numerical accuracy (`0.005` / `1e-8`)** | **100.00%** (96/96) | **100.00%** (96/96) | 100.00% (94/94) | 100.00% (1/1) |
| **Expected numerical coverage (`0.005` / `1e-8`)** | **100.00%** (96/96) | **100.00%** (96/96) | 97.92% (94/96) | 1.04% (1/96) |
| **Analytical executions completed** | **12 / 12** (100%) | **12 / 12** (100%) | 11 / 12 (91.67%) | 1 / 12 (8.33%) |
| **Answered / Partial / Clarif. / Failed** | **8 / 4 / 0 / 0** | **8 / 4 / 0 / 0** | 7 / 4 / 0 / 1 | 1 / 0 / 0 / 11 |
| **Exact row & coverage parity vs. `04b1298`** | Baseline | **12 / 12 (`rows_eq=True`, `cov_eq=True`)** | — | — |
| **SQL queries independently replayed** | 1,023 | **1,023** | — | — |
| **External claims supported (Q10–Q11)** | **1 / 17** (5.88%) | **1 / 17** (5.88%) | 1 / 17 (5.88%) | — |
| **Planner calls / repairs** | 12 / 0 | **12 / 0** | 14 / 2 | 12 / 0 |
| **Tokens (Input / Output / Reasoning)** | 12,105 / 3,313 / 3,072 | **12,105 / 3,313 / 3,072** | 13,281 / 4,309 / 4,036 | 1,145 / 286 / 264 |
| **Total / Mean / Median wall latency (s)** | 231.79 / 19.32 / 8.95* | **226.60 / 18.88 / 14.59** | 212.93 / 17.74 / 17.55 | 2.67 / 0.22 / 0.01 |

*\*Note on historical median:* `scores_qwen3_27b_v2.json` records `wall_median_s: 8.949`; the narrative summary in `EVALUATION-REPORT.md` quoted `14.94` from an earlier calculation.

**Model-selection rationale:** On the exposed 12-question benchmark under identical deterministic binding and verification, `qwen/qwen3.8-27b` outperformed `openai/gpt-oss-20b` (96/96 vs. 94/96 coverage; 0 vs. 2 repairs; Q2 succeeded vs. `json_validate_failed`) while using fewer tokens. The `openai/gpt-oss-120b` comparison was quota-confounded (11/12 failed before execution) and therefore does **not** establish a fair capability ranking against 120B.

---

## 3. Per-Question Results (Q1–Q12)

*(Internal rubric scores are from historical `04b1298` `audit-v2`; fresh `ab67a3f` matched every row, coverage, status, ordering, and external claim outcome exactly.)*

| ID | Task Scope & Operation | Numeric Slots (`1e-8`) | Status (`04b1298` / `ab67a3f`) | Audit-v2 Score (`04b1298`) | Key Notes & Deductions |
| --- | --- | ---: | --- | ---: | --- |
| **Q1** | All India Rural `GENERAL`, Sep 2026 YoY (`T_CPI_RETRIEVE`) | 1 / 1 | Answered / Answered | **100.0** | Exact observation & source replay |
| **Q2** | All India Urban, Aug 2026 fresh veg + pulses subclasses | 2 / 2 | Answered / Answered | **100.0** | 5 separate native subclass rates (`gpt-oss-20b` failed JSON validation) |
| **Q3** | All India Combined fixed-weight ex-food/fuel basket YoY | 1 / 1 | Partial / Partial | **97.0** | 396/396 obs + 198 weight receipts; `SQL 12/15` (final Decimal ratio in Python); `partial` for `release_status='unknown'` |
| **Q4** | 36 States+UTs Combined `GENERAL` Sep 2026 ranked YoY | 5 / 5 | Answered / Answered | **100.0** | Full 36-geography universe checked |
| **Q5** | 28 States Rural `01` Aug 2026 exceeding All India ref | 8 / 8 | Answered / Answered | **100.0** | Full 29-row universe (28 states + national reference) |
| **Q6** | 12 divisions Rural vs. Urban Sep 2026 spread (`pp`) | 12 / 12 | Answered / Answered | **100.0** | 24 matched observations replayed |
| **Q7** | Tamil Nadu Combined `GENERAL`, Jan–Oct 2026 index | 10 / 10 | Answered / Answered | **100.0** | 10/10 exact monthly levels |
| **Q8** | All India Urban `01` item leaves July 2026 YoY > 10 | 21 / 21 | Answered / Answered | **100.0** | 148-item universe evaluated |
| **Q9** | Current 2024 `sub_class` counts across 12 divisions | 12 / 12 | Answered / Answered | **100.0** | Recursive `parent_code` traversal (`V_CPI_CATALOGUE` 668 rows) |
| **Q10** | Kerala Combined May–Oct 2026 `04.5` proxy + web claims | 6 / 6 | Partial / Partial | **79.0** | **Ext 4/25 (−21):** `0/5` external claims verified (undated/off-scope) |
| **Q11** | TN & KA Combined Jul–Sep 2026 veg+spices + web claims | 12 / 12 | Partial / Partial | **81.0** | `SQL 8/10` (−2); **Ext 8/25 (−17):** `1/12` external claims verified (IMD Chennai `2026-09-25`) |
| **Q12** | All India Combined `01`/`02` Q1–Q3 YoY + imputation flags | 6 / 6 | Partial / Partial | **97.0** | `SQL 12/15` (−3); `Flags 15/15` (`Y=0, N=0, NULL=18` preserved) |

---

## 4. Fresh Unseen-Question Evaluation (`ab67a3f`, `qwen/qwen3.8-27b`, First Attempt)

The 13 frozen unseen questions (U01–U12 plus supplemental U13 from independent acceptance) were executed live **for the first time** on remediated commit `ab67a3f` immediately after Q1–Q12, preserving every first-attempt outcome with zero retries:

| ID | Prompt Summary | `ab67a3f` Live Outcome | Evaluation Note |
| --- | --- | --- | --- |
| **U01** | Punjab Rural June 2026 headline YoY | **Answered** (`4.25%`) | **PASS** — exact match to independent reference |
| **U02** | Health item count + list immediate group codes | **Clarification** | **PASS (remediation)** — compound count+list disclosed instead of dropping group list |
| **U03** | Rank urban education inflation (3 states) | **Clarification** | **Miss / Limitation** — did not bind native Education division |
| **U04** | Odisha/Assam/Bihar rural headline under 4% | **Partial** (728 item rows) | **Defect on `ab67a3f` (fixed post-`ab67a3f`)** — plan bound `GENERAL`, but threshold universe expanded to item descendants; fixed via `threshold_expands_descendants()` without live rerun |
| **U05** | Compare urban Maharashtra vs. Gujarat Oct 2026 Transport | **Answered** (`6.44%`, `6.63%`, `-0.19 pp`) | **PASS** — exact match to independent reference |
| **U06** | Two-item carrot–cabbage fixed-weight basket | **Clarification** | **Limitation** — inclusion clause parser supports single root only |
| **U07** | Back-series Carrot index rural Sikkim Feb 2016 | **Clarification** (`back_series_scope`) | **PASS (remediation)** — refused granular Back-series; never rebound to Current |
| **U08** | Lakshadweep Rural Feb 2026 headline YoY | **Answered** (`2.92%`) | **PASS** — exact match to independent reference |
| **U09** | Fuel prices in coastal areas Sep 2026 | **Clarification** | **PASS (remediation)** — rejected `'coastal areas'`; no `All India` default |
| **U10** | Invalid 13th month of 2026 | **Failed** (`quota_wait_exceeds_deadline`) | **Blocked by free-tier quota** (failed promptly in 0.26 s; deterministic binder clarifies) |
| **U11** | Assam March 2026 YoY + Feb–Mar index change | **Failed** (`quota_wait_exceeds_deadline`) | **Blocked by free-tier quota** (deterministic binder clarifies compound mixed measures) |
| **U12** | Manipur vs. Nagaland + income shock causal claim | **Failed** (`quota_wait_exceeds_deadline`) | **Blocked by free-tier quota** |
| **U13** | Feb 2025 Food index + NULL YoY | **Failed** (`quota_wait_exceeds_deadline`) | **Blocked by free-tier quota** |

*Summary on unseen U01–U13:* **3 exact answered** (`U01`, `U05`, `U08`), **3 verified remediation clarifications** (`U02`, `U07`, `U09`), **2 genuine generalization misses** (`U03`, `U06`), **1 real threshold universe-expansion defect** (`U04`), and **4 free-tier quota exits** (`U10`–`U13`, ~0.25 s each with zero hangs).

---

## 5. Independent Acceptance & Focused Verification Summary

- **Independent acceptance review (`04b1298`):** Verified 96/96 historical numerical slots, 1,023 SQL replays, 186 fresh focused pytest checks, substantive Layer B semantics/graph, Kerala browser pass, Transport recorded browser pass, and fresh live Transport workbench API pass (`49.74 s`, 5 Ministral calls).
- **Remediated verification (`ab67a3f`):**
  - `tests/test_semantic_planner.py`: **62 / 62 passed** (including new U09, U07, U02, U11, and positive controls).
  - `tests/test_cloud_deployment.py`: **6 / 6 passed** (build identity, token auth isolation on reads/writes, CPI-only catalogue gate, 4 KiB vs. 64 KiB request caps).
  - Model-free structured parity (Q1–Q12): **12 / 12 exact** (`rows_eq=True`, `cov_eq=True`, `0` model calls).
  - Real CPI-only HTTP Q3 (`15,496 B`): `202` submit, `401` unauthenticated poll, `partial` status, exact parity.
  - Real Chromium CPI-only browser picker: **PASS** — `MoSPI CPI` only, `GENERAL` search → 60 series → `2026-10` → `answered` (`110.05`), **0 console/page errors**.
  - Historical `04b1298` full regression: `491 passed, 196 subtests passed` *(fresh full 491-test suite not re-run on `ab67a3f`)*.

---

## 6. External Verification & Remaining Limitations

1. **Weak external explanatory verification (`1 / 17` claims):** Official web search often returns undated pages or off-scope periods. Axiom conservatively refuses to treat undated/unverified text as causal proof, keeping `Q10` (`0/5`) and `Q11` (`1/12`) as `partial`.
2. **Unseen-set limitations:** `U03` (missing Education binding), `U04` (threshold universe expansion from `GENERAL` to item descendants), `U06` (multi-item `basket of A and B` parser limit), and `U10`–`U13` (Groq free-tier quota window after 21 live completions).
3. **Exposed benchmark:** Q1–Q12 is **not** a blind held-out test; curated economic conventions exist for documented ambiguity classes. U01–U13 above provides the honest held-out signal.
4. **Automated confirmation:** Benchmark runner confirmation is distinct from an interactive human reviewing and confirming the plan scope.
5. **Observational / vintage boundaries:** Release statuses on item-level rows remain `unknown` (`Q3`), and October 2026 national headline index shows `110.05` (frozen release) vs. `110.06` (fresh API), both at `6.09%`.
