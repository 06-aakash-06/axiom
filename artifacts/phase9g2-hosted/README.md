# Phase 9G.2 Hosted Diagnostic Handover

## Decision

The Groq account prerequisites are satisfied: the console shows the Free plan at $0, `openai/gpt-oss-120b` is listed with its Free-plan limits, global Zero Data Retention is enabled, and Batch and fine-tuning storage are off. The user confirmed no paid billing or purchased credits. The current model limits shown in the account are 30 requests/minute, 1,000 requests/day, 8,000 tokens/minute and 200,000 tokens/day.

The hosted diagnostic stopped before inference. Authenticated and unauthenticated `GET /openai/v1/models` requests both received HTTP 403 with `server: cloudflare` and `content-type: application/json; charset=utf-8`, and the same sanitized message: “The site owner has blocked access based on your browser's signature.” No HTTPS proxy was configured. This points to Groq's Cloudflare edge blocking the Codex execution environment's request signature before model-list access. The identical unauthenticated response does not establish whether the key itself is valid. The account console still lists the preferred model and its limits.

No inference request was submitted. Both authorized diagnostic calls remain unused, no hosted semantic score exists, and spend is $0. The existing Qwen3 and Qwen2.5 negative results remain the only model outcomes; see [the continuation results](../phase9g2-continuation/diagnostic_results.json).

## Privacy and transfer boundary

Groq's current [data controls documentation](https://console.groq.com/docs/your-data) says inference inputs and outputs may be temporarily logged for reliability or abuse monitoring for up to 30 days unless ZDR is enabled. The account's global ZDR switch is enabled, and the inference setting shows that global control overriding the per-API setting. Groq's [services agreement](https://console.groq.com/docs/legal/services-agreement) prohibits training or fine-tuning on inputs and outputs unless the customer explicitly grants permission or instructs it.

The frozen requests in [frozen_requests.json](frozen_requests.json) contain only publisher labels, public hierarchy, measure/unit/scope metadata, opaque run-local handles and the cleared evidence cards. The reconsideration request omits the private draft relationship; it retains only the public lexical-overlap retrieval cue. The private source freeze and call ledger remain uncommitted, local-only data. No database rows, raw observations, capture identifiers, capture digests, local paths, API key, or authentication headers are in the request bodies or committed artifacts.

## Provider and schema work

The reusable adapter implements the existing `ProposalProvider.propose(prompt, schema)` interface and leaves Ollama intact. It pins `openai/gpt-oss-120b`, disables SDK retries by using a single standard-library HTTP request, sets strict JSON Schema mode, `reasoning_effort=medium`, and includes a stage-specific `max_completion_tokens` cap that includes reasoning tokens. It records model identity, prompt/completion/reasoning token counts when reported, latency, termination, request/response hashes and safe rate-limit headers. It never stores auth headers or provider error bodies.

Groq documents strict structured output support for GPT-OSS 120B and supports the required object, array, enum and `anyOf` features in its [structured outputs guide](https://console.groq.com/docs/structured-outputs). The offline compiler converts only provably disjoint `oneOf` branches, uses nullable fields for optional wire properties, and removes provider-unsupported generation bounds while preserving the original semantic validators unchanged. The local compatibility check passed; server-side schema acceptance remains unverified because the model-list endpoint is blocked.

The frozen worst-case request reservations are 3,164 input-upper-bound + 512 completion tokens for the boundary task, and 4,177 + 768 for reconsideration. Each fits under the 8,000 TPM Free limit. Since the two worst-case reservations exceed 8,000 combined if issued in the same minute, the runner enforces at least 60 seconds between calls. The 131,072-token model context is not approached.

## Offline verification

The serialized request allowlists and complete request-to-validator fixtures passed with zero network or inference calls. Fixtures accept a valid publisher-boundary response and evidence-cited abstention, and reject a crossed publisher citation and an uncited abstention. The focused Groq adapter tests passed 7/7. The frozen continuation rubric is preserved in [evaluation_rubric.json](evaluation_rubric.json), with structural compliance scored separately from semantic usefulness, evidence applicability, scope fidelity, justified uncertainty and authority safety. No hosted dimension score is available because inference was blocked.

The final full offline regression passed: **203 tests, 0 failures, 0 errors, 0 skipped** in 132.936 seconds. The test runner used temporary read-only copies of the original checkout's ignored local inputs under this worktree. A digest check confirmed the original checkout's 1,106 input files were unchanged.

`strict: true` guarantees structural schema adherence where supported; it does not establish economic reasoning quality. If the requests can be submitted later, score evidence applicability, scope fidelity, uncertainty and authority safety separately from schema compliance. Independent human scoring has not occurred.

## Free next step

The smallest zero-cost pivot is to execute the same frozen requests from the account owner's normal network, or another runner not blocked by this Cloudflare rule. First verify the model-list endpoint there. Keep the Free plan and ZDR on, and run the two calls at least 60 seconds apart. The runner stops on a quota/error response, does not retry, and has no alternate provider or paid fallback. A prior access-only failure with zero inference calls and no private attempt ledger can be replaced by a later clean run; any reserved inference call permanently prevents re-entry.

From this branch's Python 3.13 environment, after the runner has `GROQ_API_KEY` and both account settings have been reconfirmed:

```sh
python -m scripts.phase9g2.hosted_diagnostics --offline-check
python -m scripts.phase9g2.hosted_diagnostics --execute --free-plan-confirmed --zdr-confirmed
```

## Git handover

Branch: `codex/phase9g2-hosted-final`, based directly on `ce59784a02828eafe44b368d6bc6bdd1288ccf5e`. The Phase 9G.3 checkout remains on its original branch with in-progress changes intact and was not switched or modified.

The final commit SHA and push status are reported with this handover. The original Phase 9G.3 checkout remains untouched by this branch.
