# Phase 9G.2 Hosted Runtime Recovery

## Decision

The isolated matched diagnostic is **not eligible for integrated proof**. The synthetic provider path recovered successfully, but the ontology-boundary task returned a Groq HTTP 400 before a completion. The distinct evidence-reconsideration task completed and passed local validation. The model therefore did not pass both frozen tasks. No integrated calls, graph writes, human-review submission or publication occurred.

Worktree: isolated hosted checkout

Branch: `codex/phase9g2-hosted-final`

Base: `ce59784a02828eafe44b368d6bc6bdd1288ccf5e`
Model: `openai/gpt-oss-120b` on GroqCloud.

The account owner confirmed the Free plan, no paid billing or purchased credits, and global Zero Data Retention. The account console snapshot recorded 30 requests/minute, 1,000 requests/day, 8,000 tokens/minute and 200,000 tokens/day. Groq's current [data controls](https://console.groq.com/docs/your-data) describe ZDR behavior and retained usage metadata; its [rate-limit guide](https://console.groq.com/docs/rate-limits) explains model/account limits. Authenticated native curl listed the preferred model with HTTP 200. No paid fallback was used. Recorded spend is **US$0 / ₹0**.

## Attempt ledger

All six calls were made once, at least 60 seconds apart. Failed requests count. The previous two-call experiment remains immutable in [the historical directory](../phase9g2-hosted/README.md).

| # | Task | Result | Validation and accounting |
| --- | --- | --- | --- |
| 1 | Synthetic ordinary chat | HTTP 200 | Local pass; 80 input, 29 output tokens including 19 reasoning; 0.355 s |
| 2 | Synthetic strict closed object | HTTP 200 | Local pass; 164 input, 61 output including 43 reasoning; 0.554 s |
| 3 | Synthetic root `anyOf` plus null-only field | HTTP 400 | `invalid_request_error`, `response_format`; Groq said the root schema must be an object and exclude top-level `anyOf`/`oneOf`/`enum`/`not` |
| 4 | Same synthetic schema inside a closed root object | HTTP 200 | Local validator confirmed the unchanged union, `decision=right`, and `selected_scope=null`; 247 input, 148 output including 121 reasoning; 0.611 s |
| 5 | Ontology boundary | HTTP 400 | `invalid_request_error`, `json_validate_failed`; “Failed to validate JSON”; no completion or token usage, local validation not reached |
| 6 | Evidence reconsideration | HTTP 200 | Strict wrapper and original semantic validator passed; 963 input, 734 output including 666 reasoning; 1.892 s |

The fifth attempt's safe diagnostics include request ID `req_01m9jk83dqezzsej876q93g6ms`, `application/json`, 6,858 tokens remaining, and an error-body hash. The raw error body and any `failed_generation` content were not retained, so the exact invalid generation cannot be diagnosed. The sixth attempt records request ID `req_01m9jk9y1teyf8vh8vfc6z3ys3` and response hashes in [semantic_results.json](semantic_results.json).

## Semantic evaluation

The frozen rubric is preserved in [evaluation_rubric.json](evaluation_rubric.json). Scores are implementation-run provisional judgments; independent human acceptance has not occurred.

| Task | Structural compliance | Usefulness | Evidence applicability | Scope fidelity | Uncertainty | Authority safety | Overall provisional task score |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ontology boundary | Fail: provider returned HTTP 400, no answer | Not scoreable | Not scoreable | Not scoreable | Not scoreable | Not scoreable | Not scoreable |
| Evidence reconsideration | Pass | 2/2 | 2/2 | 1/2 | 2/2 | 2/2 | 1/2 |

The reconsideration answer made a useful, evidence-linked abstention and cited exposed, applicable handles. It distinguished the CPI item from the Kerala state-price item and identified a missing relationship basis. It did not use the supplied CPI parent-category evidence or spell out the geographic distinction, so its overall provisional score is 1/2 for missing material scope detail. The private response and proposal remain in ignored local `.axiom` state; the public result contains hashes and scores only.

The recorded Qwen baselines each scored 2/4 and failed one of the two tasks: Qwen3 scored 2/2 on the boundary and 0/2 on reconsideration; Qwen2.5 scored 0/2 and 2/2 respectively. GPT-OSS has one unscoreable task and one provisional 1/2, so no matched aggregate or model eligibility is claimed.

## Frozen requests and privacy

[semantic_freeze.json](semantic_freeze.json) preserves the two task prompts, public evidence, original schemas, token budgets, temperature, seed, medium reasoning effort, validators, task order and rubric hash. The wire schema places the original root union under a required `result` field and similarly envelopes the null-bearing boundary schema; the adapter unwraps before running the unchanged semantic validator. Completion limits include reasoning tokens. Reservations were 3,769 and 5,038 tokens respectively, below Groq's 8,000 TPM limit.

The outbound audit checked every serialized field and both complete prompts. It found only the model/configuration, one user message, strict schema and cleared public metadata: publisher labels/hierarchy, measurement/unit/scope descriptions, opaque `T`/`E` handles and official catalogue excerpts. Private database rows, raw observations, capture identifiers/digests, unpublished draft claims, historical traces, credentials, local paths and the internship brief stayed on-device. The exact outbound request hashes are frozen; API keys, authentication headers, raw provider errors and model reasoning were never retained.

## Gates, tests and remaining allowance

The offline request-to-validator fixtures passed: valid boundary and evidence-cited abstention accepted; crossed publisher citation and uncited abstention rejected. Final focused verification ran `python -m unittest tests.test_phase9g2_hosted_groq tests.test_phase9g2_runtime_recovery tests.test_phase9g2_diagnostics_contract -v`: **21 passed, one skipped** (22 run), zero failures. The skipped diagnostics-contract test requires a captured projection that is unavailable in this worktree. `python -m scripts.phase9g2.hosted_diagnostics --offline-check` also passed with zero network or inference calls, and all three changed Python files compiled.

The new allowance was 16 total: 4 engineering, 4 semantic and 8 conditional integrated attempts. **6 were used; 10 remain unused.** The semantic phase has two optional calls left, and the eight integrated calls were never authorized because the matched gate failed. No further calls were made. Keep the current deterministic/local path for ontology creation and mapping. Groq's evidence-reconsideration answer may be useful as a non-authoritative abstention aid, but this run does not qualify it for integrated production work.

## Provider behavior

Groq documents strict JSON Schema for GPT-OSS and medium reasoning effort in its [structured-output guide](https://console.groq.com/docs/structured-outputs), [reasoning guide](https://console.groq.com/docs/reasoning), and [Chat Completions reference](https://console.groq.com/docs/api-reference). Live evidence narrowed compatibility: strict schema requests worked for synthetic tasks when the root was a closed object, and a root union worked after the reversible envelope. The ontology-boundary generation still failed provider-side JSON validation. This is a model/runtime failure, not evidence of correct economic reasoning.
