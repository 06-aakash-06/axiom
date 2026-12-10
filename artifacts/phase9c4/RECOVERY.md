# Phase 9C.4 — Diagnosis and Live Trial Ledger

## Root-cause findings

1. **The initial failure was not JSON truncation.** The Qwen3 proposal response was parse-valid and within the 1,024-token output budget, but selected `denotes` with source-term handle `T0` at both endpoints. The output schema allowed that endpoint shape; deterministic validation rejected it because denotation requires a source term and a draft concept. The model did not produce a usable claim, and no Adjudicator ran.
2. **The first pairwise repair improved endpoint discipline.** The model could only select two visible `T#` cards; the coordinator fetched exact metadata; the second decision constrained endpoints to those two terms and citations to evidence returned for them. The model selected a state-level and district-level Coconut term and correctly requested geographic counterevidence.
3. **That first counterexample attempt exposed a tool and loop defect.** `find_counterexample(..., facet="geography")` had no geographic scoring rule, returned zero records, and the model requested the same search again. The coordinator allowed that repeat and ended partial without a claim. Geography search now ranks source terms whose native `geography_levels` differ, prefers same-dataset evidence, and the post-retrieval schema allows only proposal or abstention.
4. **A graph-rebuild defect surfaced in the scripted integration fixture.** Claim alternatives are stored as JSON text. Graph composition previously converted that text to a tuple of characters, causing otherwise valid claims with multiword alternatives to fail graph construction. It now decodes the JSON array.
5. **The remaining gate is semantic quality.** Qwen3 proposed `distinct_from` for the state-level and district-level Coconut terms based on geography and native-code differences. Its Adjudicator rejected the claim. Qwen2.5 chose a different pair—Kerala Coconut production and WPI Coconut Oil—and explicitly abstained because the returned metadata did not establish a direct economic relationship. Both outputs were structurally usable; only the Qwen3 proposal reached claim adjudication, and it was rejected.

## Runtime and frozen inputs

All requests went to the loopback Ollama `/api/generate` endpoint. Ollama reported version `0.33.0`. No source packet was sent to a hosted service.

| Model | Installed identity | Runtime capabilities | Per-call settings |
|---|---|---|---|
| `qwen3:8b-q4_K_M` | digest `500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41`; 8.2B; Q4_K_M | completion, tools, thinking | context 8,192; output 1,024; temperature 0; seed 719; timeout 180 s; retries 0; `think` omitted |
| `qwen2.5:7b-instruct-q4_K_M` | digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`; 7.6B; Q4_K_M | completion, tools | same settings |

The runtime’s structured-output schema was sent directly as the request `format` value. The traces preserve that exact schema and the returned JSON. Qwen3 traces report zero returned thinking characters; no `think` parameter was sent, so this does not establish whether the model used internal reasoning. The matched Qwen2.5 trial used the same projection, query, packet, schemas, budgets, seed, and provider settings; only the model identity changed.

The frozen projection was `phase9c2-structure-v2`, ID `projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1`. The Qwen3 initial pair-selection prompt was 4,558 characters; its schema constrained both endpoints to the 12 visible catalogue cards. The comparison schema constrained relation, endpoints, obligation names, and evidence handles. The exact adaptive comparison packet cannot exist until the model chooses a pair; the trial runner records the resulting packet, prompt, schema, and response before each request.

## Trial ledger

| Trace | Calls / roles | Wall / inference time | Result |
|---|---:|---:|---|
| `qwen3_trial_1.jsonl` | 2: Explorer ×2 | 21.647 / 21.546 s | Selected `inspect_term(T0)`, then returned a self-denotation proposal. Deterministic endpoint validation rejected it. 0 claims, 0 Adjudicator calls, 0 candidates. |
| `qwen3_pairwise_trial_2.jsonl` | 3: Explorer ×3 | 20.203 / 20.066 s | Selected `T0`/`T1`; requested `geography` counterexample; retrieval returned 0; repeated the request. 0 claims, 0 Adjudicator calls, 0 candidates. This trace records the pre-fix tool/loop failure. |
| `qwen3_pairwise_trial_3.jsonl` | 4: Explorer ×3, Adjudicator ×1 | 21.151 / 20.932 s | Requested geography evidence, received six records, proposed `distinct_from`, then Adjudicator rejected the claim. 1 claim, 0 candidates. |
| `qwen25_pairwise_trial_4.jsonl` | 2: Explorer ×2 | 17.149 / 17.048 s | Selected `T0` and WPI `Coconut Oil` (`T13`), then abstained and named missing economic linkage evidence. 0 claims, 0 Adjudicator calls, 0 candidates. |

Total: **11 requests**, 1 Adjudicator call, 11 tool events, 80.150 s aggregate wall time, and 79.592 s aggregate model-call time. The per-call timings are present in every trace. The phase cap was 18; seven calls remained unused. The first pairwise freeze, `QWEN3_PAIRWISE_TRIAL_2_FREEZE0_SUPERSEDED.json`, was stopped at preflight because its endpoint enum included 17 handles, including hierarchy-only references. It made zero model calls. The corrected freeze restricted choices to the 12 visible term cards.

## Claim, evidence, and dispositions

The only live claim is `claim:7c444636e26a08915d5bc3491aa31ec33c2964640e418a85486cbfd243552174`, from run `run:ba49b9e6121c45e9bbad0e2db2c16ac9`, projection `projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1`.

- The Explorer chose `T0` (Kerala agriculture `C:Coconut`, `state_or_ut`) and `T1` (Kerala agriculture `3:Coconut`, `district`).
- It requested a geography counterexample. The tool returned T1 plus Groundnut, Mustard, Paddy (Autumn), Paddy (Summer), and Paddy (Total), with native `geography_levels`, labels, and units. The proposal cited only the original pair evidence, `E0` and `E1`; it did not cite newly retrieved handles `E12`–`E16`.
- The model proposed `distinct_from`, stated that different geographic scopes and native codes indicated distinct concepts, and left the relation-specific `distinguishing_feature` obligation unsupported. It listed alternative explanations and further evidence needed.
- The Qwen3 Adjudicator returned `reject`. It noted that the two terms shared label, measures, and units and that scope/code differences alone did not establish distinct economic concepts. No human publication occurred.
- Candidate export for this run returned **zero**. The rejected claim was not promoted into an analytical candidate.

The Qwen2.5 abstention is a separate run, not a claim disposition. It accurately described the two source meanings (agricultural production versus a WPI coconut-oil index) and requested economic linkage evidence; it asserted no unsupported relationship.

## Coverage and evaluation boundaries

| Measure | Observed |
|---|---:|
| Projected source terms / publisher hierarchy edges / pinned captures | 2,161 / 1,801 / 6 |
| Live model-selected pair comparisons | 3 |
| Live relationship proposals / claims | 1 / 1 |
| Claims adjudicated / rejected / unresolved / accepted | 1 / 1 / 0 / 0 |
| Explicit model abstentions | 1 |
| Live Phase 9D candidates / qualified candidates | 0 / 0 |
| Human-reviewed or published claims | 0 |

The pinned publisher metadata and exact native bindings were checked locally. This was not an independent human annotation or an external source audit. The Qwen3 Adjudicator is a separate agent role running the same Qwen3 weights, not an independent human evaluator. No statistical histories or association profiles were run; no Phase 9D inference or discovery engine was started.

## Test evidence

- Targeted pairwise contract, exact metadata retrieval, geography counterexample, and scripted orchestration tests: **4 passed** in 18.607 s after the final code changes.
- Earlier complete semantic-induction module check: **10 passed**; the final offline suite supersedes it for overall status.
- Final offline regression: **120 passed; 0 failures, 0 errors, 0 skips** in 82.215 s. Full output: [FULL_OFFLINE_REGRESSION.log](FULL_OFFLINE_REGRESSION.log).
- `py_compile`, `git diff --check`, and `axiom-semantic run --help` checks passed.

These are engineering checks. They do not establish that the semantic interpretation is correct or that the candidate-quality acceptance benchmark has passed.
