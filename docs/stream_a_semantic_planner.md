# Stream A semantic planner handover

## Contract and scope

This worktree starts at shared contract commit `97c74dabb2c850977a8ec0d612e2c2ffcdd247ea`. The frozen `analytical_contracts.py` and all six Stream A architecture documents were read before implementation. The contract was not modified. The architecture's public boundary is preserved: `SemanticPlanner.propose()` returns a validated frozen `Proposal`; deterministic binding returns a frozen `PlanV1`, `Clarification`, or `Unsupported`. No SQL or observations are executed here.

## Model boundary and local binding

The final model-facing strict schema has three top-level fields:

```json
{
  "operation": "one frozen Operation value",
  "concepts": [{"kind": "category|geography", "phrase": "request-grounded concept"}],
  "ambiguities": ["material unresolved choice"]
}
```

The model does not emit dates, sectors, measures, thresholds, ranking parameters, weights, native identifiers, assumptions, SQL, or a restated question. The planner copies the original request into the frozen `Proposal.scope_text`. It derives display intent from the validated operation. Candidate category and unmatched-geography phrases must be grounded in the original request, then bound against the local native catalogue. Duplicate keys, extra keys, unsafe strings, wrong concept kinds, unresolved candidates, oversized arrays, provider failures, and a second malformed result fail closed. A single repair is available within `Budget.max_model_calls`; a provider `json_validate_failed` can consume that same repair slot.

Dates and quarter spans, known geographies, Rural/Urban/Combined scope, measures, numeric thresholds, counts, ranks, and operation parameters are derived from the original user text. User overrides take precedence. Ambiguous scope, unavailable periods, unsupported geographies, and conflicts return `Clarification`. Explicit conventions cover all-India/combined/current defaults, latest period, headline-to-GENERAL binding, published YoY, the two quarter methods, fixed published basket weights without silent renormalization, and the confirmation required for a core proxy.

`SemanticCatalogue` reads only CPI catalogue metadata through a read-only SQLite connection. The verified local catalogue has 668 category nodes, 37 geographies, 3 sectors, and 166 monthly periods, with `2026-10` latest at the time of the run. The provider prompt contains the original synthetic question, the latest-period anchor, native geography/sector labels, and a 16-item category context. Capture IDs and observation values are excluded. Deterministic binding retains the complete hierarchy and resolves ancestors/descendants from native parent links.

## Groq recommendation and quota pacing

Three corrected representative positive probes passed with `openai/gpt-oss-120b` through the existing `GroqCloudProvider` and strict JSON Schema. The provider factory `recommended_groq_provider()` selects strict schema and header-aware pacing. It reads `GROQ_API_KEY` from the process environment; the evaluation launcher loads the existing owner-controlled `~/.config/axiom/groq.key` file after checking ownership, non-symlink status, and mode `0600`. No key is printed or stored in this worktree.

Stream A does not impose a fixed 60-second delay when headers show enough quota for the next request. It compares the next request's conservative reserved token budget with `x-ratelimit-remaining-tokens`; it waits for the reported reset when the reserve does not fit, and respects request reset when no requests remain. It uses a 60-second fallback only if quota headers are absent. The in-process request lock serializes concurrent calls. Separate processes still need a shared coordinator if they may issue requests concurrently.

The account's GET-only model access check returned HTTP 200 and confirmed model availability without inference tokens. The last inference response observed `100` request and `8,000` token limits, `82` remaining requests, and `6,620` remaining tokens in that response's rate window. These are response-header readings from the experiment, not a guarantee of current account quota.

### Focused GPT-OSS results after the schema redesign

| Probe | Actual proposal | Local binding | Call latency | Input/output tokens |
|---|---|---|---:|---:|
| Sector comparison | `compare`; no extra concepts; no ambiguity | `PlanV1`: Tamil Nadu, Rural and Urban, GENERAL, October 2026, published YoY | 1.008 s | 1,116 / 371 |
| Latest complete quarter | `quarterly_yoy`; no extra concepts; no ambiguity | `PlanV1`: Q3 2026, six matched months, All India/Combined/GENERAL, index method `ratio_of_quarter_mean_indices` | 0.939 s | 1,112 / 309 |
| Hybrid research | `hybrid`; no extra concepts; no ambiguity | `PlanV1`: Kerala, Urban, latest available month, published YoY, one external evidence request; no search was performed | 0.930 s | 1,116 / 268 |

All three proposals used one model call and zero repair calls. Their combined input/output usage was 3,344 / 948 tokens. The hybrid run's end-to-end planner time was 22.69 seconds because quota-aware pacing waited; its model call itself took 0.930 seconds. The first quarter probe incorrectly asked for Q4 2026 when the catalogue ended at October. The binder correctly clarified that November and December were unavailable. The probe was corrected to Q3, and the corrected positive passed. No unseen paraphrases or negative controls were run after the user's request to stop the broken benchmark and inspect three representative positives first.

### Earlier Groq screening retained for comparison

Before reducing the schema to three fields, strict-schema responses frequently failed despite valid JSON shape:

- Comparison: one valid proposal selected `compare`, but chose index and reported ambiguity; the binder clarified.
- Ranking: both permitted calls failed sector-field grounding.
- Threshold: the repair made the proposal parse, but the model still reported ambiguity and chose index.
- Fixed-weight basket: the first proposal failed category grounding; the repair call raised `GroqHTTPError`. That earlier trace did not preserve its HTTP status.
- Hybrid: the first call returned HTTP 400 `json_validate_failed`; its repair put a non-date phrase in the period field.
- The quarter probe also had a provider JSON-generation failure in one run and a separate Q4 out-of-range clarification. The corrected Q3 query passed only after the schema redesign.

The provider response headers showed remaining quota during this screening; the errors were semantic or JSON generation failures, not an observed 429 quota rejection. The runner was interrupted before unseen paraphrases and negative controls.

## Historical local-model evidence

The following results were recorded before the final three-field schema. The user's instruction stopped further local screening, so they are preserved as historical selection evidence rather than treated as validation of the redesigned planner.

| Local model | Recorded probes | Outcome and observed failures |
|---|---|---|
| `qwen3:8b-q4_K_M` | Earlier six-case screen | Compare 42.518 s, rank 57.992 s, threshold 56.726 s, quarter 38.232 s, hybrid 35.186 s failed proposal validation; weighted basket was rejected by the input preflight in 0.013 s. A later three-case run was 0/3: compare 42.327 s and rank 57.853 s restated the question; hybrid 35.186 s was not grounded. |
| `ministral-3:8b-instruct-2512-q4_K_M` | Six cases | 0/6. Compare, basket, quarter, and hybrid failed grounding after repair; rank and threshold timed out at about 45 s. End-to-end times were 53.098, 45.011, 45.021, 54.462, 49.037, and 44.086 s respectively. |
| `gemma4:e2b-it-q4_K_M` | Comparison, ranking, hybrid | 0/3 at 44.285, 27.182, and 15.048 s. It failed candidate grounding; the hybrid proposal also put geography/sector concepts in the category field. |
| `phi4-mini:3.8b-q4_K_M` | Comparison, ranking, hybrid | 0/3 at 21.452, 16.854, and 13.048 s. Candidate grounding failed; hybrid selected the operation but marked the request ambiguous. |
| `qwen2.5:7b-instruct-q4_K_M` | Comparison, ranking, hybrid | 1/3. Comparison bound in 33.018 s; ranking and hybrid failed candidate grounding in 30.672 and 28.947 s after repair. |

One later Qwen2.5 ranking screen was interrupted by the user before a proposal result and is not counted. No local model was screened after the user requested that screening stop.

## Frozen interface gaps and limitations

- The architecture describes catalogue labels and hierarchy, but frozen `CatalogueView.categories()` exposes only `CategoryRef(code, level)`. `SemanticCatalogue` supplies additive rich-node and parent-link methods; the contract remains unchanged.
- The frozen `Proposal` has no typed operation-parameter object or dedicated assumptions field. `scope_text` is the sole original-text channel, so Stream A puts the complete original user request there. Typed parameters and convention IDs are constructed locally in `PlanV1`.
- `bind(proposal, catalogue)` has no caller-provided `Budget`. Proposal generation honors the supplied model-call budget; binding applies the contract's deterministic scope ceilings. This prevents a caller from passing a custom binding budget through the frozen interface.
- The successful provider sample is three targeted positives, not a broad generalization result. The previous local-model measurements predate the schema redesign. Unseen paraphrases, negative controls, and a post-redesign local comparison remain untested.
- Quota-aware state is process-local. Independent processes need an external coordinator to avoid racing account-wide limits.

## Verification and ownership

Using `.venv-phase9c2/bin/python` (Python 3.13.11), the focused suite passed: 60 tests and 3 subtests across Stream A planner, frozen analytical contracts, and the existing Groq adapter contract. `py_compile` passed for the Stream A planner, catalogue, convention module, provider, factory, and evaluation script. Live planning generated typed proposals and `PlanV1` values only; no database query or external request execution took place.

Implementation and verification were performed by the primary agent without delegation. The worktree was not pushed or merged. Do not stage the untracked frozen architecture directory, local symlinks, data, captures, or credential files.
