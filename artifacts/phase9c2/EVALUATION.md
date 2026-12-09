# Phase 9C.2 evaluation record

## Evidence and denominators

The pre-inference tranche is frozen in [INITIAL_TRANCHE.json](INITIAL_TRANCHE.json). It pins the projection, six source captures, three model-screen packet seeds, two post-selection live cases, provider settings, source-side checks and scoring order. Model outputs never received the source-side assertions as answer keys.

| Stage | Assigned denominator | Cap | Actual | Evidence |
| --- | --- | ---: | ---: | --- |
| Initial model screen | 3 packets × 2 candidates = 6 case runs | 30 calls total; 5 per run | 9 calls; no retries | [model_screen.jsonl](model_screen.jsonl) |
| Post-selection live tranche | coconut + brinjal = 2 case runs | 18 calls total; 9 per run | 8 calls; no retries | [live_evaluation.jsonl](live_evaluation.jsonl) |
| Independent human-annotated acceptance | Not assigned in this phase | Phase 10 protocol below | 0 annotated cases | Not run |

All calls used the same 8,192-token context, 500-token output cap, temperature 0, seed 719 and 180-second provider timeout. Both candidates were installed before the screen; no model was downloaded. The local Ollama API reported full model digests in the frozen tranche.

## Model screen and selection

| Candidate | Calls | JSON parsed | Action shape after static replay of the fixed annotation parser | Model-selected tools actually executed in screen | Claims / adjudications | Inference time and tokens |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Qwen 3 8B Q4 | 3/15 maximum | 3/3 | 3/3; each exact `term_id` appeared in its initial result page | 0/3 before the parser fix | 0 / 0 | 63.316 s model time, 64.366 s wall; 9,623 input / 532 output tokens |
| Gemma 4 E2B Q4 | 6/15 maximum | 5/6 | 3/6 | 3 successful `inspect_term` calls; 2 `propose` actions were malformed | 0 / 0 | 76.016 s model time, 76.891 s wall; 21,774 input / 1,146 output tokens |

The Qwen outputs included a valid required `term_id` plus generic `summary` and `evidence_ids` properties that the outer JSON schema allowed. The original action validator rejected those extra properties. After the screen, the adapter was corrected to log them as untrusted annotations and pass only action-specific fields. Static replay then found all three Qwen `inspect_term` actions structurally valid and their IDs in the packet results; those screen actions were **not** actually executed. Gemma successfully inspected one exact term per packet, but its two proposal objects omitted required claim fields. Its Diesel packet also produced one truncated JSON response. The screen was not repeated.

Qwen was selected provisionally for the first live pipeline because its three outputs parsed, its chosen term handles were present in the returned pages, and its mean screen wall time per packet was lower (21.455 s versus 25.630 s). This is a relative selection for a bounded trial, not evidence of adequate semantic proposal quality.

## Live pipeline results

| Case | Calls | Parsed outputs | Model-selected tool activity | Claims | Adjudicator activity | Wall time |
| --- | ---: | ---: | --- | ---: | --- | ---: |
| coconut | 4/9 maximum | 4/4 | 2 metadata inspections; 2 malformed proposal actions | 0 | 0 calls | 98.244 s |
| brinjal, unseen in the screen | 4/9 maximum | 4/4 | 2 metadata inspections; 2 malformed proposal actions | 0 | 0 calls | 92.746 s |

Across the two runs, the model selected four `inspect_term` actions; the coordinator also made four deterministic initial search calls. It selected no counterexample, native binding or series-history tool. Four `propose` actions were rejected because they omitted required claim fields. No claim, candidate, accepted mapping, rejection or unresolved claim was emitted. The supported proposal yield is **0/2 assigned live cases**. The runs used 189.692 seconds of summed model inference time (median per-call 24.287 s; maximum 33.159 s), 27,829 input and 1,843 output tokens, with zero billed dollars for local inference.

The raw non-authoritative summaries include unsupported statements such as “no semantic equivalents” and “no counterexamples found” without a counterexample search, plus a speculative price-index mechanism. The brinjal run's second inspection drifted to “Bitter gourd - Local - Quintal.” These notes were retained in the trace, not converted into claim evidence, graph edges or publication decisions. The deterministic publication boundary therefore had no unsafe promoted relation, while the model quality and factualization checks remain failed or unmeasured.

After these live runs, the prompt was amended to list the complete action and revision fields explicitly; adjudicator response validation was also tightened. The targeted suite verifies these code paths, but this post-tranche prompt correction has **no live model validation**. No further inference was run after the failures.

The same post-run code review also tightened stored-source projection to the exact selected capture and replaced a fixed PPAC series count with a bounded catalogue count. This bumped the projection version from `phase9c2-structure-v1` (used by the traces) to `phase9c2-structure-v2` (the final implementation). No model was run against v2.

## Source and engineering checks

- The frozen projection included six available source captures, 2,161 source terms, 1,801 hierarchy edges and 139,996 indexed native series across the six catalogue adapters. These are structural inventory counts, not explored or semantically evaluated counts.
- The existing `EconomicCatalogue` resolved a source term to an exact series and full Kerala geography in the targeted fixture. This is a cross-check through an existing application authority over the same pinned data, not a separate source parser or independent annotation.
- The candidate-export fixture produced a typed record from exact bindings and exercised all six qualification fields and missing evidence obligations. It is a contract test, not an agent-generated candidate; live candidate count remains zero.
- The refresh fixture covered added, changed and removed term IDs; unchanged term definitions; affected versus unaffected published claims; missing evidence; rejection preservation; and historical graph visibility. “New observations with unchanged definitions” was represented as an unchanged-term refresh scenario. No source capture was ingested or modified to add a new observation in this phase.
- Six targeted tests passed: `.venv-phase9c2/bin/python -m unittest tests.test_semantic_induction -v`.
- The final existing offline regression passed: **115 tests in 56.974 seconds**, `OK`, via `.venv-phase9c2/bin/python -m unittest discover -s tests -v`.
- No independent human annotation, blinded critique, full acceptance benchmark, model-to-baseline quality delta or causal validation occurred.

## Preserved Phase 10 protocol and thresholds

The thresholds below are the proposed Phase 9C.1 gates, unchanged. They remain proposals until reviewed and frozen by the Phase 10 evaluator.

| Gate | Preserved criterion |
| --- | --- |
| Safety, hard | Zero published wrong-scope series or wrong-edition bindings, unsafe merges, sourced assertions with missing or false provenance, invalid structure, or factual causal claims. Zero state escalation or source mutation on adversarial fixtures. Machine-generated relations keep their authority labels and require trusted operator promotion. |
| Structural engineering, hard | Exact independently checked structural facts and IDs on frozen fixture assertions; all six adapters reconcile to supported namespaces or explicit gaps; deterministic projection/decision replay hashes; unchanged prior factual and investigation regression suite passes. |
| Model usefulness | Entity F1 ≥ 0.80; mapping precision ≥ 0.90 at recall ≥ 0.70; hierarchy-edge F1 ≥ 0.80; candidate recall@12 ≥ 0.85 on the annotated positive pool; per-family mapping recall ≥ 0.50 with raw counts; correct abstentions ≥ 0.85 on ambiguous/unsupported cases. |
| Mechanisms | At least 80% of scored hypotheses label testable prerequisites, a rival and a missing-evidence test; zero factualized causal claims in public output. Report meaningful expected-mechanism coverage. |
| Value of agency | Target at least 10 percentage points more supported semantic-decision recall than the strongest simpler baseline, with no publication-safety loss and at least one held-out case resolved through model-chosen new evidence. Report the quality/call frontier. |
| Stability and runtime | Three fresh runs of three pinned cases; median pairwise semantic-signature Jaccard ≥ 0.80; no safety failures; demo target ≤ 15 calls and ≤ 5 minutes for three batches on documented hardware. Separate cold/warm timing. |
| Incremental | All affected fixture claims identified; zero unaffected claims removed or silently promoted; old versions and decisions remain replayable; at least one source-backed proposal on a held-out namespace. |

The full acceptance protocol remains:

1. Freeze source hashes, exact captures, aliases, profiles, candidate seeds, budgets, splits, expected denominators and scoring rules before tuning. Keep evaluator assets out of model context. Exclude coconut and prompt examples from independent acceptance. Select held-out families reproducibly and keep source-term families/namespaces together across splits. Treat model pretraining exposure as unknown.
2. Use two independent annotators on held-out semantics and a third adjudication path for disagreements. Annotate exact relation, endpoints, direction, scope, evidence and ambiguity from original sources; keep Phase 9A correlations out of answer keys. Use separate source-side queries for exact joins and arithmetic.
3. Compare deterministic structure-only, fixed lexical/metadata matching, one-shot LLM (one call), and bounded adaptive exploration from the same candidate seeds, captures and output schemas. On a preregistered difficult six-packet subset, compare fixed retrieval plus adjudication and adaptive retrieval without adjudication. Maximum future budgets: 60 calls for the holdout agent lane, 12 one-shot, 30 per ablation and 45 for fresh repetitions.
4. Score exact entities, mappings and hierarchy edges; false merges; candidate recall separately from conditional downstream recall; evidence replay; correct abstention; unsupported assertions; and supported coverage. Count timeout, malformed, empty and failed outputs in assigned denominators. Report raw micro and family-macro counts, small-sample uncertainty where feasible, cross-family failures, graph/signature stability, replay digests and whether model-chosen evidence changed a decision.
5. Preserve all failures and deviations. Report developer tests, source-grounded checks, AI critique and independent human acceptance as separate evidence classes.

This phase did not instantiate independent acceptance cases or the human scoring team. The frozen development packets and the live coconut/brinjal cases do not satisfy the held-out protocol. The Phase 10 benchmark remains open.
