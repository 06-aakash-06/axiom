# Phase 9G.2 handover

## Outcome

The connected graph and independent reader slice is implemented. The required live ontology-to-reader proof is **not complete**: the matched diagnostic exposed two evidence-contract defects, so neither local model is eligible for the separately budgeted integration case. The four diagnostic calls are preserved, no calls were retried, and no learned claim was created or published. There is no proposal ready for human review, so the publication checkpoint was not reached.

The initial implementation commit is `232de898ba385c85ad7561f9320c39a98b929bec`. The handover and follow-up offline validator/schema fixes are committed later on the same branch. The branch descends from the approved Phase 9G.1 revision `003986edb2d9ed67b83ae76970092b3f9de82841`; Phase 9E `6c49154f07a79b4a87602600c46ddbc07d56bed8` and protected `main` `4bc67d80d8bec44a3277a7811342759f06911589` remain ancestors.

## Implemented contracts

- `SemanticTools` can opt into compact economic cards and run-local `T#` / `E#` / `B#` / `N#` handles. Exact term, capture, series, selector and digest bindings remain in server memory. Existing full-identity model views remain the default.
- The existing Explorer can be scoped to a publisher family and choose its own terms and next evidence action. The existing Adjudicator remains separate. `BudgetedLocalProvider` assigns output budgets by role, verifies the installed model digest before generation, and records token, model and termination guards in the existing model-call receipt.
- `graph_neighborhood` accepts an explicit root, projection and graph version; bounds traversal at depth 3 and 40 nodes; resolves canonical IDs and unambiguous native aliases; returns connected edges, direction-aware contiguous paths, evidence/claim/replay references, status and authority, gaps, omissions and continuation. It reports historical versions separately and does not expose draft claims as current published knowledge.
- CLI `neighborhood` and application `/graph` use that same traversal service. CLI `read` uses a separate graph-reader call and accepts only current published paths with server-verified path and evidence handles. Semantic metadata cannot authorize statistical or causal claims.
- Offline fixture coverage includes a synthetic reviewed edge whose graph version adds a retrievable path, status/version rejection, citation applicability, draft exclusion, endpoint integrity, continuation and context failure controls. This is fixture integration, not a live published-claim proof.

## Context verification and matched diagnostic

`context_budget.json` records exact pinned Qwen tokenizer/template identities, installed Ollama digests and GGUF checks. The tokenizer vocabulary and all 151,387 merge entries matched each local GGUF with zero mismatches. Model-specific active vocabularies were 151,669 (Qwen3) and 151,665 (Qwen2.5); GGUF vocabularies were 151,936 and 152,064. The GGUF pretokenizer and BOS/EOS IDs also matched. No model weights were downloaded.

Preflight counts the rendered `/api/generate` prompt, schema and request metadata with the exact tokenizer, adds a 256-token provider reserve, and checks actual `prompt_eval_count` after each call. Input target is 2,500 tokens; hard ceiling is 5,500. The context window is 8,192, with stage output reservations of 512 for boundary/adjudicator and 768 for reconsideration/explorer/comparison/reader. A maximum fitting prompt, the next over-limit case, missing tokenizer/model, telemetry, truncation, incomplete completion and post-call overrun are exercised offline.

The four frozen inputs were two publisher-metadata tasks, each sent once to both installed models. `diagnostic_freeze.json` records the source identities, prompt/schema digests, measured bounds and pre-frozen provisional rubric. Per-call telemetry is in `diagnostic_results.json`:

| Call | Model / task | Input / output tokens | Time (s) | Provider | Result |
|---:|---|---:|---:|---|---|
| 1 | Qwen3 · ontology boundary | 352 / 258 | 20.996 | complete, `stop`, no guard violation | **Rejected**: source-assertion evidence lookup expected `handle`; compact cards supplied `evidence_handle`. |
| 2 | Qwen3 · evidence reconsideration | 489 / 167 | 10.194 | complete, `stop`, no guard violation | Schema-valid abstention against new publisher hierarchy; citations were not machine-checkable because the frozen abstention schema had no evidence-handle field. |
| 3 | Qwen2.5 · ontology boundary | 365 / 284 | 17.716 | complete, `stop`, no guard violation | **Rejected** for the same source-assertion handle mismatch. |
| 4 | Qwen2.5 · evidence reconsideration | 502 / 158 | 8.822 | complete, `stop`, no guard violation | Schema-valid abstention against new publisher hierarchy; citations were not machine-checkable for the same schema reason. |

All four returned the pinned model identity and input/output telemetry. Total: 1,708 input tokens, 867 output tokens, 57.728 seconds of summed model time, $0 local inference cost. The raw ledger and frozen private prompts remain in ignored `.axiom/phase9g2/diagnostics/`; the public result contains hashes and compact dispositions, not free-text model responses. Independent human scoring was not performed.

After preserving these outcomes, the source-assertion resolver was fixed to accept compact `evidence_handle` cards, and the diagnostic-only reconsideration contract now requires exposed evidence handles on abstention. New unit tests cover both corrections. The key mismatch was the first boundary validation failure; since no saved response was re-parsed, any downstream per-assertion applicability remains unassessed. **The frozen results were not re-parsed or re-run**, and remain failures for this evaluation. The changes cannot retroactively make the four-call model comparison valid.

## Graph evidence and uncompleted comparison

On the captured local store, a read-only live neighbourhood probe used root `term:21a87c0721afc1e4fdbb510245b5bc900de79c395d944b82280abccfb2e9f558`, projection `projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1`, and active graph version `graph:ab27094d2bf4a6a833f25b4130552301a9874ed1971ed4cef404afce86853364`. The page returned 40 nodes, 39 edges, 40 paths, zero dangling edges and a continuation. The same root/version worked through the CLI service and `/graph` view.

The synthetic version-transition test shows that a reviewed fixture relation changes the retrievable neighbourhood and adds a contiguous evidence path. No live learned edge was published. Consequently, no before/after reader answer or equal-budget lexical/native comparator was run; no agency advantage is claimed. The active graph and semantic database were not modified by the diagnostic.

The exact read-only live traversal command was:

```sh
.venv313/bin/python -m src.axiom.semantic_cli neighborhood \
  'term:21a87c0721afc1e4fdbb510245b5bc900de79c395d944b82280abccfb2e9f558' \
  --projection 'projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1' \
  --version 'graph:ab27094d2bf4a6a833f25b4130552301a9874ed1971ed4cef404afce86853364' \
  --depth 3 --limit 40
```

## Gates and review state

- **Gate C — semantic acceptance:** not passed in this phase. Two boundary outputs were rejected by the original validator, and the two reconsideration outputs lack machine-bound citations. No independent human acceptance exists.
- **Gate D — numerical/statistical:** not part of this ontology-to-reader run. Phase 9E's `PASS_BOUNDED_CAPTURED_CPI_SURVEY` remains the prior bounded result; it was not extended or re-scored here.
- **Gate CD — combined semantic-to-investigation:** not passed. There is no human-published learned relation consumed by a second agent and no matched retrieval comparison.

No actual approval was requested or simulated. The six-call integrated allowance was unused because model eligibility was not established. The diagnostic cap of four was exhausted; no local retry, hosted call, publication receipt, data ingestion or model download occurred. The 24 targeted Phase 9G.2 tests and 12 existing semantic-induction tests pass. The single full historical offline regression was not run because the gated integration did not complete; run it once after a future eligible, authorized integration.

## Continuation and reproduction

From the repository root with the existing `.venv313`, captured local stores and pinned model environment:

```sh
.venv313/bin/python -m unittest discover -s tests -p 'test_phase9g2_*.py' -v
.venv313/bin/python -m scripts.phase9g2.prepare_context
.venv313/bin/python -m src.axiom.semantic_cli neighborhood 'term:<canonical-id-or-native-alias>' \
  --projection 'projection:<id>' --version 'graph:<id>' --depth 3 --limit 40
```

The four-call diagnostic is already consumed. `diagnostics --finalize` only rebuilds the sanitized report from its existing private ledger; it does not invoke a model. **Do not run `--execute` again.** The current results are not a usable eligibility decision. A subsequent phase must authorize and freeze a valid diagnostic design before any further inference. The reader CLI is available as:

```sh
.venv313/bin/python -m src.axiom.semantic_cli read 'term:<canonical-id>' \
  'What does the published source relationship establish?' \
  --projection 'projection:<id>' --version 'graph:<current-id>'
```

That command makes a local model call and currently has no newly published Phase 9G.2 edge to demonstrate. Do not treat it as the completed acceptance proof.

The approved Phase 9G.1 blueprint permits a future two-call stronger-model diagnostic only after separate authorization, with a $2 hard ceiling, verified retention/training terms, and only cleared public metadata paraphrases, synthetic/audited evidence and opaque handles. Keep local observations, captures, unpublished claims, prompts, traces, paths and credentials on-device. Because this run's evaluation contracts were defective, the current evidence does **not** establish that a stronger model is needed or justify spending that budget. See [the approved execution blueprint](../../research/phase9g1/EXECUTION_BLUEPRINT.md#gates-and-experiment-budgets).
