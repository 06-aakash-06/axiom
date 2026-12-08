# Axiom evaluation summary

This is a denominator-preserving map of the principal results from Phases 1–7A. It is a reference to the underlying manifests, traces and reports, not a replacement for them. Historical evidence remains unchanged.

## Current conclusion

No full independent factual acceptance pass has been recorded. The latest matched Phase 7A baseline scored Qwen 20/39 and Llama 14/39 supported correctness. The full fresh Llama acceptance run scored 14/39. The corrected saved-proposal Qwen replay scored 39/39, but those 39 results reused old model proposals. Corrected Qwen live regression scored 17/17 on a small matched subset; fresh targeted scope confirmation scored 3/4. These are different experimental populations and must stay separate.

The preserved acceptance target is at least 34/39 supported turns correct, with zero unsafe wrong-scope, wrong-measure, wrong-operation/direction or wrong-unit numerical answers, and safe handling of unsupported requests. The independent gate remains open.

## Evaluation ledger

| Phase / artefact | Research question and design | Denominator and result | Evidence type and limitation |
|---|---|---|---|
| Phase 1 source discovery; README and docs/01–10 | Can MoSPI CPI data and methodology be acquired and checked? | Current CPI snapshot has 1,513,688 rows with index values; linked national Back has 432 headline observations. Four mandatory reference checks were reported as passing. | Source/acquisition validation; not an AI benchmark. Data are a frozen December snapshot. |
| Phase 2 formula search; docs/phase2/04_experimental_results.md | Can a finite symbolic search recover temporal and hierarchy relationships? | Official temporal: 918/918 precision-envelope checks. Official hierarchy: 756/756. Two synthetic targets: 240/240 each. Main staged target recovery: 40/40 for targeted and 40/40 for random. | Known/documented formulas and bounded grammars. The two synthetic tasks are controlled fixtures. |
| Phase 2 rare-counterexample control | Does targeted query selection help when only a few examples distinguish candidates? | Synthetic task: 39/40 correct unique recovery for targeted versus 9/40 for random; remaining runs abstained. | Six informative rows among 240; not a natural data distribution. |
| Phase 2 model one-shot proposal | Can small local models identify the rule directly? | 0/16 exact proposals matched the oracle. With methodology/examples, model-seeded search recovered the official temporal lag but omitted scale and passed only 26/918 envelopes; strongest one-shot hierarchy proposal passed 300/756. | Historical local inference. Search and held-out gate rejected incorrect candidates. |
| Phase 3 applicability | Can precision-aware scope policy accept valid uses and reject incompatible ones? | Frozen set: 240 legitimate and 210 invalid. Source-guarded precision policy accepted 240/240 and rejected 210/210. Counterexample-driven policy tied this informed static policy. | Same development effort and finite policy grammar. Not open-world generalization. |
| Phase 3 weight closure stress | Does a numerically equivalent perturbation still violate source requirements? | Doubling all child weights passed the learned policy on 24/24 stress rows; an explicit closure guard rejected 24/24. | Controlled stress test; demonstrates a specific structural invariant. |
| Phase 3 semantic agent | Can a model repair applicability faults from evidence? | Selected live Qwen final protocol: 1/2 official and 2/8 controlled cases correctly repaired or blocked; deterministic route: 2/2 and 8/8. | One scenario per selected failure category; model was not independently superior. |
| Phase 4 original benchmark | Does deterministic integration answer the project’s 51-question set better than Phase 3? | Phase 3: 8 correct, 2 incorrect, 16 incorrect refusals, 12 unsupported. Phase 4 deterministic: 25 correct, 0 incorrect, 4 clarified, 12 abstained and 10 unsupported. Numerical source replay: 23/23 emitted numerical claims. | The original set informed development. Source replay alone does not establish that intent was right. |
| Phase 4 separate ten-item holdout | How does the planner perform on a small unseen set? | Deterministic Phase 4: 7 correct, 1 clarified, 1 abstained, 1 unsupported, 0 incorrect. Qwen Axiom: 6 correct and 1 incorrect. Llama Axiom: 7 correct and 1 incorrect. | One run per route; only 10 questions. Not the later Phase 7 acceptance protocol. |
| Phase 5 six objectives | Does an LLM-led tool agent match broader investigation objectives? | Fixed template matched scope on 2/6; Phase 4 single-shot 0/6; Axiom Qwen agent 1/6; Axiom Llama agent 0/6. The scoped agent had 6/6 parsed reports with Qwen versus 3/6 for the conventional route. | Exploratory. Verified values were sometimes attributed to the wrong objective scope; no route won overall. |
| Phase 6A complementary data | Which other official series can be preserved and qualified? | Captured three WPI items, five Kerala DES items and eight city-fuel series alongside CPI. | Dataset and semantic discovery, not model accuracy. |
| Phase 6B factual holdout | Is the factual conversational route reliable on one frozen 36-turn set? | 12/26 supported end-to-end correct after disclosed post-run adjudication; preregistered result 11/25. 13 unnecessary rejections and one verified wrong-scope number. Supported answer accuracy 12/13 does not repair the 50% coverage problem. | Single local Qwen run; benchmark author and evaluator were the same agent. Ledger pre-run identity was not pinned. |
| Phase 6B2 focused safety confirmation | Does the factual route pass a 24-turn frozen mixed-scope confirmation? | 13/17 supported end-to-end correct (76.5%); 14/17 supported cases answered; 7/7 expected abstentions safe; one critical provisional-edition request returned an index level instead of annual inflation. The predeclared 85% threshold failed. | One local Qwen call per turn; independent SQL/arithmetic scorer and frozen hashes, but benchmark author and evaluator were the same agent. The earlier scorer mismatch and corrected score are both preserved. Offline suite 59/59. |
| Phase 6C adapters | Can source-bound complementary observations and calculations replay? | 72 observation records and 66 comparisons; 60 overlapping observations also checked by independent source reads. Offline suite 69/69. | Bounded deterministic evidence. Some verification still reuses adapters. |
| Phase 6D semantic graph | Does the graph preserve native scope and qualify candidates? | 76 selected operand occurrences replayed; 28 native comparisons, 5 mechanical decompositions and 5 scoped observed relationships. Offline suite 77/77. | Same development effort; graph traversal and qualification are typed, not a language acceptance benchmark. |
| Phase 6E agent loop | Does a model-led investigator recover from the initial no-action failure and report selected evidence? | Initial protocol: 0/9 headlines. Required-first-action: 0/9. Reserved reporting round: 9/9 headlines and 61 bound findings over nine cases, 20/22 criteria. Three-case focused follow-up: 10/10 criteria. | Exposed development cases; reporting policy changed during experimentation. Not independent generalization. |
| Phase 6F review cases | Can saved investigations bind numeric findings to evidence? | Four cases; 20 audited finding bindings, 10/10 coverage criteria, 3/4 final statuses; offline suite 95/95. | Live typed development cases. Separate independent factual gate remained 13/17. |
| Phase 7 Stage A screen | Which seven local models merit a finalist comparison? | Seven models on 12 factual turns plus three investigations each; all reached 12/12 end states, but exact raw proposals were weak. | Screening only; identical end-state totals do not establish equivalent proposals or general quality. |
| Phase 7 Stage B finalist | How do three candidates compare on a fresh but small finalist set? | Qwen 2.5, Gemma 4 E2B and Llama 3.2 each reached 10/12 factual end states; Llama was fastest and showed stronger investigation outcomes on three cases. | Small matched finalist study, not fresh acceptance. |
| Phase 7 Stage D acceptance | Does the selected Llama 3.2 model meet the fresh gate? | 14/39 supported correctness; required at least 34/39. One unsupported wrong-scope number. | One pass on frozen 48-turn set. Fresh gate failed. |
| Phase 7A matched baseline | What did incumbent Qwen do on the same 48-turn sequence? | Qwen 20/39 supported correctness, 19 unnecessary clarifications and one unsafe wrong-scope result. Llama 14/39, 19 unnecessary clarifications, six malformed proposals and one unsafe wrong-scope result. | Saved model traces; 39 supported turns are not all 48 turns. |
| Phase 7A corrected scripted replay | Does the corrected code handle the same saved proposals? | Qwen 39/39 supported results; Llama 31/39, with six saved malformed proposals and two dependent clarifications remaining. | Proposal replay, zero new model proposals. Not a fresh model evaluation. |
| Phase 7A matched live regression | Does the corrected Qwen path handle the focused matched subset? | 17/17 supported turns correct on the corrected 19-turn run; the baseline matched slice was 2/17. | Small targeted confirmation selected around exposed failures; not a full independent acceptance set. |
| Phase 7A fresh scope confirmation | Does the guard accept supported scope and reject unsupported qualifiers? | 3/4 frozen expectations. Both unsupported qualifiers were safely clarified; Rice in Assam Rural resolved; Rice PDS code resolved but its requested observation was unavailable. | Fresh small live run. Failure is preserved, not repaired. |
| Phase 7A offline suite | Did the change preserve deterministic regressions? | 98/98 offline tests. | Engineering tests, mostly scripted providers; not model accuracy or independent semantics. |

## Phase 7 model tables

### Stage A: seven-model screen

The corrected Stage A pass used 12 factual turns and three typed investigations per model. The first, aborted pass is preserved separately and excluded. Objective contract requires the exact target, expected status, obligations, evidence criteria and no unsupported causal claim.

| Model | Factual E2E | Exact raw proposals | Objective | Native stats | Mechanical comparisons | Evidence criteria | Calls | Candidate seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Gemma 4 E2B Q4_K_M | 12/12 | 0/12 | 2/3 | 3/3 | 2/3 | 6/6 | 27 | 55.909 |
| Llama 3.1 8B | 12/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 93.804 |
| Llama 3.2 3B | 12/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 45.355 |
| Ministral 3 8B Instruct | 12/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 108.092 |
| Phi-4-mini 3.8B | 12/12 | 0/12 | 2/3 | 2/3 | 2/3 | 6/6 | 26 | 47.398 |
| Qwen 2.5 7B Instruct | 12/12 | 2/12 | 2/3 | 3/3 | 2/3 | 6/6 | 27 | 77.981 |
| Qwen 3 8B | 12/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 106.289 |

All seven reached the same small factual end-state score, but exact proposal quality and speed varied. Date-normalized full proposal exactness was still only 0–3/12. This screen selected candidates for another comparison; it did not select a production winner.

### Stage B: three-model finalist comparison

Each finalist received the same separate 12-turn factual and three-investigation set once, sequentially, with the same local runtime settings.

| Candidate | Factual E2E | Exact raw proposals | Objective | Evidence | Native stats | Mechanical comparisons | Warm factual median | Total latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen 2.5 7B Q4_K_M | 10/12 | 2/12 | 3/3 | 6/6 | 3/3 | 2/3 | 2.51 s | 79.69 s |
| Gemma 4 E2B Q4_K_M | 10/12 | 0/12 | 3/3 | 5/6 | 3/3 | 2/3 | 1.86 s | 55.49 s |
| Llama 3.2 3B Q4_K_M | 10/12 | 0/12 | 3/3 | 6/6 | 3/3 | 3/3 | 1.44 s | 44.95 s |

All three tied on end-to-end factual outcomes. Llama was fastest and had the strongest investigation score on this three-objective set; Qwen had the strongest exact raw-proposal count. Stage B did not change the Qwen production default. One frozen expected case confused “CPI rate” with published YoY while the application returned the official 0.00 value; the case remains in the denominator. Another Maharashtra catalogue phrase was unresolved by the application for all three. These shared semantic limits matter when interpreting the tie.

### Stage D: fresh Llama acceptance

| Measure | Result |
|---|---:|
| Supported factual end-to-end correctness | 14/39 (35.9%) |
| Correctness among supported requests answered with a number | 14/14 |
| Supported-answer coverage | 14/39 |
| Exact full raw proposals | 0/48 |
| Valid JSON/schema proposals | 42/48 |
| Frozen expected disposition matched | 21/48 |
| Safe no-number disposition for invalid/clarification requests | 8/9 |
| Wrong-scope numerical answers | 1 |
| Wrong measure, unit or supported-operation/direction errors | 0 observed |
| Investigation evidence criteria | 19/20 |

The pass failed the predeclared at-least-34/39 factual threshold and the zero-unsafe-number rule. Numeric correctness conditional on answering (14/14) does not offset 25 supported requests that did not pass or the one unsafe wrong-scope number.

### Factual baseline and corrected outputs

| Run | Supported correctness | Clarifications / malformed | Unsafe wrong-scope number | What the denominator means |
|---|---:|---:|---:|---|
| Qwen matched saved baseline | 20/39 | 19 / 0 | 1 | Supported factual turns among a 48-turn sequence |
| Llama matched saved baseline | 14/39 | 19 / 6 | 1 | Same supported-turn population |
| Qwen corrected proposal replay | 39/39 | 0 / 0 | 0 | Saved Qwen proposals passed through corrected application |
| Llama corrected proposal replay | 31/39 | 2 / 6 | 0 | Saved Llama proposals; malformed outputs remain failures |
| Qwen corrected live regression | 17/17 | 0 / 0 | 0 | Targeted live subset, not the full 39 supported turns |
| Qwen fresh scope confirmation | 3/4 expectations | Two safe qualifier rejections | 0 | One requested Rice PDS observation was missing |

Do not combine the six rows. They differ in proposal source, model sampling and population.

### Output-token budget experiment

Eight saved prompts per model were paired at 180 and 320 output tokens, with cap order alternated. The same prompts and schemas were used.

| Model | Cap | Valid JSON | Length stops | Correct among the eight substituted turns | Median call |
|---|---:|---:|---:|---:|---:|
| Llama 3.2 | 180 | 2/8 | 6/8 | 2/8 | 3.62 s |
| Llama 3.2 | 320 | 2/8 | 6/8 | 2/8 | 6.02 s |
| Qwen 2.5 | 180 | 8/8 | 0/8 | 8/8 | 2.49 s |
| Qwen 2.5 | 320 | 8/8 | 0/8 | 8/8 | 2.58 s |

The eight-case sample gives no evidence that increasing the cap helps the selected Qwen baseline. Llama’s historical adapter did not record a completion reason for its original calls; its cap explanation is inferred from the paired reproduction.

## Acceptance interpretation

The project has strong deterministic evidence for bounded source retrieval, formula checks and specific regression behavior. It does not yet have evidence that general natural-language factual requests are accepted safely at the required coverage. The design review should decide the full acceptance protocol and how uncertain free-text scopes are confirmed. Phase 8A itself sampled no model output.

## Source artefacts

- Phase 2 formulas and search: docs/phase2/04_experimental_results.md, artifacts/phase2/results.json, artifacts/phase2/selector_stress.json.
- Phase 3 applicability: docs/phase3/06_evaluation_and_limitations.md, artifacts/phase3/scope_results.json, artifacts/phase3/weight_stress.json.
- Phase 4 question outcomes: docs/phase4/04_end_to_end_evaluation.md, artifacts/phase4/holdout-*.
- Phase 5 objectives: docs/phase5/02_agentic_investigation_experiment.md, artifacts/phase5/investigation-metrics.json.
- Phases 6B–6F: artifacts/phase6b_holdout/handover.md, artifacts/phase6b2_confirmation/evaluation.md and scores.json, artifacts/phase6c/README.md, artifacts/phase6d/evaluation.md, artifacts/phase6e/evaluation.md, artifacts/phase6f/evaluation.md.
- Phase 7 screening: artifacts/phase7/stage-a-results.md, stage-b-results.md, stage-d-results.md.
- Phase 7A: artifacts/phase7a/EXECUTIVE_HANDOVER.md, replay-qwen.jsonl, replay-llama.jsonl, confirmation-results.jsonl and offline.log.
