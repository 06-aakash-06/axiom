# Phase 7 publication receipt

**Repository:** [06-aakash-06/axiom](https://github.com/06-aakash-06/axiom)

**Branch:** `main`

**Baseline:** `53c357e26e14e3c1840b8ad54710c7d4ba5ddaf0`

**Phase 7 evidence commit:** `c07e56aa1021e39f9c8de78bf1f84f94bf52c36b`

**Push status:** pushed to `origin/main` on 2026-12-08; verified with `git ls-remote`, which returned the same commit SHA.

**Production changes:** none; the local Qwen 2.5 runtime default is unchanged.

The commit contains the hardware and model inventory, current official provider research, frozen benchmark inputs and ground truth, local run traces and checksums, failure/scoring audits, model selection recommendation, and executive handover. It contains no model weights, virtual environments, caches, provider credentials, or original internship documents. A credential-pattern scan returned no matches. No hosted model was called; recorded inference cost was **$0.00**.

## Validation recorded before publication

- Offline suite: **95/95 passed** (`artifacts/phase7/final-offline-tests.log`).
- Phase 6F inherited protected-artifact/integrity gate: **passed** (`artifacts/phase7/final-phase6f-preservation-verified.log`).
- Phase 4 preserved hashes: **7/7 passed** (`artifacts/phase7/final-phase4-preservation.log`).
- Phase 7 frozen sidecars and raw JSONL trace hashes: **all passed** (`artifacts/phase7/final-artifact-sidecars.log`).
- Phase 7 Python harness compilation and staged whitespace check: **passed**.

## Experiment result

The fresh factual acceptance **failed** at **14/39 supported turns**, with one wrong-scope numerical answer. The selected Llama 3.2 3B local model had promising typed investigation performance at **19/20 evidence criteria**, but it missed one required series. No candidate earned a production promotion; the recommendation is to keep Qwen 2.5 and the existing deterministic verification architecture. Peak memory was not measured; the evidence contains the 2.02 GB model file size and a post-run host memory sample.

The report records initial direct historical checker invocations that failed due to missing repository import path or earlier-phase checksum assumptions. The canonical Phase 6F preservation wrapper passed and is the reported integrity result.
