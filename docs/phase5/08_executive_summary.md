# 08 Phase 5A executive summary

Phase 5A verified and preserved the Phase 4 platform, tested open-ended local-LLM investigation against deterministic baselines, audited assignment readiness and originality claims, and prepared complete December 7 design-review and technical-defense documentation.

## Summary of findings

1. **Phase 4 platform is preserved and verified (`01_checkpoint_and_integrity.md`):**
   - `35/35` automated tests passed; `4/4` live eSankhyiki reference checks (`MOSPI_LIVE_VALIDATION=1`) passed in `0.535 s`; `6/6` local UI smoke routes returned HTTP 200; CLI multi-step, `verify --mode both`, `impact`, and `mechanism` demos succeeded.
   - `data/processed/cpi.sqlite`, `preserved.sha256`, `holdout.sha256`, and operational `.axiom/reviews.jsonl` (`4` pending proposals, `0` approvals) retained exact pre-Phase-5 digests.
2. **Open-ended local-LLM investigation did not beat deterministic baselines (`02_agentic_investigation_experiment.md`):**
   - Evaluated 6 frozen multi-step objectives (`artifacts/phase5/objectives.json`) across `phase4_single_shot`, `fixed_template`, `conventional_agent`, and `axiom_agent` using local `qwen2.5:7b-instruct-q4_K_M` and `llama3.1:8b` (`$0` API cost).
   - `fixed_template` matched `2/6` scopes in `7.09 s` (`54` verified claims, `0` errors). `axiom_agent` (`qwen2.5:7b`) matched `1/6` scopes in `294.94 s` (improved JSON report completion `6/6` vs `3/6` conventional), and `llama3.1:8b` matched `0/6` scopes (halved redundant loops `14` vs `28` conventional).
   - Crucially, both 7B–8B models failed to populate nullable string parameters (`geography`, `period`, `category`), causing `qwen2.5:7b` to misattribute verified default `All India` (`6.09%`) results to Kerala, Chandigarh, and CFPI in prose despite `0` unsupported raw decimals.
   - **Architectural decision:** Keep **deterministic planning + strict typed tools + independent verification** as Axiom's default architecture.
3. **Evaluation & benchmark audit (`11_independent_evaluation_protocol.md`):**
   - Audited `docs/benchmark.jsonl` (regex coupling in `understand()`, 12 duplicate single-fact items, `SAFE` not checking abstention reason, `CPI33` misclassified as `unsupported` instead of failed abstention) and built `scripts/phase5/blind_eval.py` for strictly isolated blind external evaluation.
4. **Assignment & originality audit (`03_assignment_requirement_audit.md`, `04_originality_and_limitations.md`):**
   - Ground-up solutioning, semantic governance, model-selection justification, and verification/guardrails are **Strongly Demonstrated**; multi-dataset generalization, unconstrained NL parsing, and reviewer data-bundle packaging remain **Partially Demonstrated / Open Risks**.
   - Originality claim is strictly scoped to adapting counterexample-guided applicability repair and raw-source rational replay into a governed statistical semantic layer.
5. **Reviewer accessibility (`07_reviewer_accessibility.md`):**
   - A clean isolated setup in `/tmp` installed `requirements.lock` and passed all `35` tests + `6` UI checks in `26.73 s` when the frozen data (`395 MB` uncompressed, `~160 MB` gzipped) was present. Remaining blocker: `data/` is `.gitignore`d, Windows requires WSL2/Docker (`fcntl`/`pwd`), and Poppler `pdftotext` is required.
6. **Design review & study readiness (`05`, `06`, `09`, `10`):**
   - Produced a 15-minute December 7 walkthrough (plus 2-minute CLI fallback), an 8-module technical study guide, a line-indexed codebase walkthrough, and a 43-question technical Q&A bank.

## Artefact index (`docs/phase5/` & `scripts/phase5/`)

- [01_checkpoint_and_integrity.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/01_checkpoint_and_integrity.md) · [02_agentic_investigation_experiment.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/02_agentic_investigation_experiment.md) · [03_assignment_requirement_audit.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/03_assignment_requirement_audit.md)
- [04_originality_and_limitations.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/04_originality_and_limitations.md) · [05_design_review_preparation.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/05_design_review_preparation.md) · [06_technical_qa.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/06_technical_qa.md)
- [07_reviewer_accessibility.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/07_reviewer_accessibility.md) · [09_project_study_guide.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/09_project_study_guide.md) · [10_codebase_walkthrough.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/10_codebase_walkthrough.md)
- [11_independent_evaluation_protocol.md](file:///Users/aakash/Documents/Intern-2/docs/phase5/11_independent_evaluation_protocol.md)
- `scripts/phase5/{objectives.py,investigate_exp.py,score_investigations.py,blind_eval.py}` and `artifacts/phase5/`
