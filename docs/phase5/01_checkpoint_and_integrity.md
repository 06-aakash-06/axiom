# 01 Phase 4 checkpoint and integrity verification

Verified on **5 December 2026** before any Phase 5A edits or new experiments.

## Environment and source state

- **Repository state:** Local Git branch `main` with no commits yet (`No commits yet`; all project files untracked prior to submission).
- **Python runtime:** `Python 3.13.11` inside `.venv313`.
- **External binary:** Poppler `pdftotext` version `25.06.0`.
- **Locked dependencies (`requirements.lock`):** `certifi==2026.11.20`, `charset-normalizer==3.5.3`, `et_xmlfile==2.0.0`, `idna==3.21`, `openpyxl==3.1.5`, `pypdf==6.10.2`, `requests==2.32.5`, `urllib3==2.8.0`.
- **Local Ollama models present (`http://127.0.0.1:11434`):** `qwen2.5:7b-instruct-q4_K_M`, `llama3.2:3b`, `llama3.1:8b` (plus 64k-context variants).

## Integrity digests

| Asset | SHA-256 | Status |
|---|---|---|
| `data/processed/cpi.sqlite` | `21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a` | Verified (`preserved.sha256`) |
| `artifacts/phase2/results.json` | Matches `artifacts/phase4/preserved.sha256` | OK |
| `artifacts/phase2/traces.jsonl` | Matches `artifacts/phase4/preserved.sha256` | OK |
| `artifacts/phase2/ontology_overlay.json` | Matches `artifacts/phase4/preserved.sha256` | OK |
| `artifacts/phase3/scope_results.json` | Matches `artifacts/phase4/preserved.sha256` | OK |
| `artifacts/phase3/agent_runs_v3.json` | Matches `artifacts/phase4/preserved.sha256` | OK |
| `artifacts/phase3/demo/results.json` | Matches `artifacts/phase4/preserved.sha256` | OK |
| `artifacts/phase4/holdout.json` | `015a4858d0cad922a8ceb11560dcf8c901234cb0e6a82126c178f5e73f5d0f59` | OK (`holdout.sha256`) |
| `.axiom/reviews.jsonl` | `59b31f6415b9925e65eb7df44ad50b33331b280e332fba8757ce8d8e16d8b289` | Operational ledger: 4 staged `pending` rules, 0 approvals |

## Verification runs executed

| Check | Command | Observed outcome |
|---|---|---|
| Preserved manifests | `shasum -a 256 -c artifacts/phase4/preserved.sha256 && shasum -a 256 -c artifacts/phase4/holdout.sha256` | 8/8 OK |
| Full automated test suite | `python -m unittest discover -s tests -v` | 35/35 tests `OK` in `17.035s` (Phase 1 snapshot + 4 mandatory refs, Phase 2 discovery, Phase 3 runtime/audit, Phase 4 integration) |
| Live eSankhyiki reference checks | `MOSPI_LIVE_VALIDATION=1 python -m unittest discover -s tests -p test_references.py -v` | 4/4 `OK` in `0.535s` against live MoSPI API & November 12 PDF release |
| Local UI smoke suite | `python -m scripts.phase4.smoke` | 6/6 endpoints returned HTTP 200 with expected backend strings (`/`, `/?q=...`, `/discovery`, `/registry`, `/impact`, `/impact?event=publication`) |
| CLI multi-step + verify + impact + causal | `python -m src.axiom.platform --sandbox ...` | Gap investigation (25 verified claims, `1.20` pp gap, `0.572224` Food & beverages, `-0.001568` residual), `verify --mode both` passed all 25 claims + composition, rule & publication impact events ran, causal mechanism returned `abstain_event_effect` |

## Preserved Phase 4 evaluation baseline

From `artifacts/phase4/benchmark-*.json` and `holdout-*.json`:

- **51-question development benchmark (`axiom_deterministic`):** 25 correctly answered, 4 correctly clarified, 12 correctly abstained, 10 unsupported, 0 incorrect answers, 0 incorrect refusals; 23/23 numeric match and 23/23 verified claims.
- **10-question frozen holdout (`axiom_deterministic`):** 7 correctly answered, 1 correctly clarified (`H05`), 1 correctly abstained (`H03`), 1 unsupported (`H09`), 0 incorrect; 6/6 numeric targets met and 6/6 verified; 1 failure recovery (`H03`); `1.54s` total.
- **10-question frozen holdout (`qwen2.5:7b-instruct-q4_K_M` Axiom vs Conventional):** Axiom Qwen scored 6 answered, 1 abstained, 1 clarified, 1 unsupported, 1 incorrect (`5/6` numeric, `9/10` rubric, `7.02s`); Conventional Qwen scored 6 answered, 0 abstained, 1 clarified, 1 unsupported, 2 incorrect refusals (`5/6` numeric, `8/10` rubric, `5.33s`). Axiom Llama 3.2 3B scored 7 answered, 1 clarified, 1 unsupported, 1 incorrect refusal (`6/6` numeric, `9/10` rubric, `4.52s`).

## Phase 4 platform status and known limitations

- **Preservation:** Phase 4 code under `src/axiom/`, Phase 2–4 artifacts, `.axiom/reviews.jsonl`, and `data/processed/cpi.sqlite` remain completely intact. All Phase 5A exploration lives under `scripts/phase5/`, `artifacts/phase5/`, and `docs/phase5/`.
- **Known limits carried forward:** Lexical `understand()` rules cover bounded CPI phrasings and do not parse arbitrary NL; `cpi.sqlite` is git-ignored (see `07_reviewer_accessibility.md`); operational `.axiom/reviews.jsonl` has only `pending` proposals awaiting explicit owner review.
