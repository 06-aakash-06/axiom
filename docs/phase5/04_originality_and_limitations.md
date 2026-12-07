# 04 Originality, evidence boundaries, and defensible claims

This audit strictly separates established methods, our engineering adaptation, empirical evidence on official data, controlled/synthetic controls, and unverified future potential.

## Eight-layer separation of claims

| Category | What belongs here | Exact boundary |
|---|---|---|
| **1. Documented official formulas** | Annual YoY inflation `100 × (I_t / I_{t-12} - 1)`, Young/Laspeyres weighted mean `Σ(w_i I_i)/Σw_i`, division YoY contribution `100 × w_i × (I_{i,t} - I_{i,t-12}) / Σ_j(w_j I_{j,t-12})`. | Published by MoSPI (CPI Expert Group Report §4.6, §4.6.2, Annex 5.3). Axiom did **not** invent these formulas. |
| **2. Established research methods** | Counterexample-Guided Inductive Synthesis (CEGIS), falsification-based logic/rule induction (POPPER-style), interval arithmetic for rounded data, W3C-style provenance / hash-chained audit logs, bitemporal (valid-time vs transaction-time / as-issued) data versioning. | Standard computer-science and statistical-database techniques; cite prior art without claiming algorithmic invention. |
| **3. Existing engineering approaches** | SQLite fact store, typed tool schemas, JSON schema-constrained LLM output (Ollama), loopback Python HTTP server, unittest regression suites. | Lightweight, deliberate engineering choices (`src/axiom/`, `src/discovery/`). |
| **4. Our algorithmic adaptation** | Bounded typed expression grammar with **publication-precision rounding intervals** (`±0.005` vs `±0.05`) + **counterexample-driven applicability repair** (`learn()` in `src/axiom/scope.py`) that diagnoses *why* a valid formula fails (metadata/guard violation vs series precision vs missing operand) and proposes structured repairs. | Grammar and statistical roles are human-curated. Primary `targeted` vs `random` formula selection **tied** (40/40, ~3 labels each). Rare-counterexample advantage (`39/40` vs `9/40`) was shown **only in a synthetic control**. |
| **5. Our integrated knowledge evolution workflow** | End-to-end loop connecting **Discovery counterexample → Staged proposal → OS-owner hash-chained review (`approve`/`reject`/`restore`) → Runtime applicability gating → Independent raw-source rational replay → Claim dependency index & Impact revalidation** (`historical` vs `current` validity). | Demonstrates end-to-end operational governance; does not yet measure reduction in human maintenance hours in production. |
| **6. Official-data experimental evidence** | 1,514,120 CPI observations; 918/918 temporal & 756/756 hierarchy formula checks; 108/108 linked Back-series precision reconciliations (e.g., Jan 2022 `6.01%`); Oct 2026 TN–All India 25-claim accounting gap (`1.20` pp); Aug 2026 `4.82% → 4.83%` revision replay; 4 mandatory live checks. | Linked Back observations (`2013–2024`) were already encountered during Phase 2 exploration, so Phase 3 reconciliation is **historical replay**, not wholly unseen real-world discovery. |
| **7. Controlled & synthetic experimental evidence** | Synthetic formula discovery (`240/240` each on non-standard temporal & quadratic-weight tasks); synthetic rare-counterexample control (`39/40` vs `9/40`); 24 uniform weight-doubling stress cases (`24/24` rejected only with explicit closure guard); 192 controlled scope faults in the 450-case applicability cohort; 4 evidence-tampering tests. | Controlled validations prove structural necessity of guards and verifier checks; they are not natural field distributions. |
| **8. Unverified future potential** | Generalizing beyond CPI to WPI, IIP, NAS/GDP, or PLFS; measuring actual human-effort savings in ontology maintenance; full unconstrained natural-language semantic parsing; automated multi-snapshot ingestion and cross-agency joins. | Explicitly outside current verified claims. |

## Explicit negative results and qualifications

1. **Formula discovery is not the flagship breakthrough:** CPI formulas are documented in MoSPI methodology and recovered by the schema+methodology baseline with zero label queries (`2/4` overall, `2/2` official).
2. **Applicability refinement tied an informed static baseline:** On the 450-case frozen Phase 3 evaluation, the learned policy scored `240/240` valid accepted and `210/210` invalid rejected — **identical** to an informed static precision-aware policy (`240/240`, `210/210`). Moreover, the uniform weight-scaling stress test showed the learner dropped the weight-closure guard because single-weight perturbations failed numerically anyway; explicit source-defined constraints remain mandatory.
3. **Local LLMs did not outperform deterministic planning on structured tasks:**
   - Phase 2 one-shot formula proposals: `0/16` exact matches (`llama3.2:3b`, `qwen2.5:7b-instruct-q4_K_M`).
   - Phase 3 repair diagnosis: `3/10` live Qwen vs `10/10` deterministic (`3` wrong Qwen proposals blocked by verifier).
   - Phase 4 10-question holdout: `6/10` (Axiom Qwen), `7/10` (Axiom Llama), `7/10` (Deterministic Axiom, 0 errors, 1.54s).
4. **Natural-language coverage is bounded:** Phase 4's `understand()` uses deterministic lexical/regex patterns tailored to CPI concepts and evaluated templates. Unseen paraphrases and out-of-scope domains remain brittle.
5. **Generalization beyond CPI is unverified:** Supporting datasets (WPI, IIP, GDP, PPAC) were surveyed in Phase 1 and hit certificate/login/coverage barriers; only CPI is integrated operationally.

## Practical value despite tying a static policy (Interview framing)

- **Why build counterexample-driven repair if an informed static rule ties it?**
  An informed static rule assumes the engineer *already knows every edge condition in advance* (such as linked Back indices being printed to 0.1 while Current is printed to 0.01). In practice, statistical edge conditions emerge asynchronously when new series, bridges, or revisions arrive. Axiom provides a **reproducible mechanism** to detect contradictions against raw data, pinpoint *whether* the flaw is precision, dimension mismatch, or missing evidence, stage a citation-backed repair for human approval, and automatically identify which past claims are affected when rules or releases change.
- **What future experiment would establish maintenance-effort savings?**
  A controlled longitudinal onboarding study introducing unseen official datasets (e.g., IIP base changes, WPI provisional-to-final revisions, state-level sparse baskets) and measuring **engineer time-to-diagnose, missed edge cases, and false-claim rates** with Axiom's contradiction-to-proposal workflow versus manual inspection.

## Concise, interview-ready originality statement

> *"Axiom does not claim to invent new statistical formulas or new ML algorithms. Our contribution is adapting counterexample-guided applicability refinement and provenance-pinned rational verification into a governed semantic layer for official Indian statistics — so that an AI platform detects when a valid formula is applied to an incompatible series or precision regime, repairs the scope with human sign-off, independently replays every number from raw government files, and tracks the impact on prior answers when rules or releases change."*
