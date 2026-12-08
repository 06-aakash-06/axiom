# Stage B finalist comparison

Run date: 2026-12-08. Three finalists each received the same frozen 12 factual turns and three typed investigations once. Runs were sequential on the same Mac, with the same local Ollama provider, model context, seed, temperature, output cap, timeout, application code and tool/evidence interface. No hosted calls or retries were made. Benchmark hashes and frozen inputs are in `stage-b-manifest.json`; raw calls and outputs are in `stage-b-runs/`.

| Candidate | Factual end-to-end | Raw schema | Exact raw proposals | Investigations: objective | Evidence criteria | Native stats | Mechanical comparisons | Cold first call | Warm factual median | Total case latency | Input/output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen 2.5 7B Q4_K_M (baseline) | 10/12 | 12/12 | 2/12 | 3/3 | 6/6 | 3/3 | 2/3 | 8.12 s | 2.51 s | 79.69 s | 16,228 / 1,287 |
| Gemma 4 E2B Q4_K_M | 10/12 | 12/12 | 0/12 | 3/3 | 5/6 | 3/3 | 2/3 | 7.43 s | 1.86 s | 55.49 s | 15,656 / 1,229 |
| Llama 3.2 3B Q4_K_M | 10/12 | 12/12 | 0/12 | 3/3 | 6/6 | 3/3 | 3/3 | 3.47 s | 1.44 s | 44.95 s | 16,411 / 1,460 |

Each candidate made 27 model calls (12 factual plus 15 across the three investigations); there were no provider failures. Total case latency includes the first cold model load and excludes the short unload command. All finalist weights were fully resident on the Metal GPU during sampled calls. The exact local digests, sizes, contexts and per-call resource snapshots are retained in the traces.

## Interpretation

- All finalists tied at 10/12 against the frozen end-to-end factual expectations. Their 12/12 JSON/schema validity does not imply that each proposed every field exactly: strict all-field raw proposal matches were 2/12 for Qwen and 0/12 for Gemma and Llama.
- The final application produced eight to ten more fully correct cases than each candidate's strict exact raw proposal count. This gap is consistent with the semantic and verification layers correcting or tolerating proposal mismatches; it is not an isolated causal estimate of reconciliation because the complete application includes deterministic resolution, evidence binding and verification.
- Qwen had the strongest exact raw-proposal score in the fresh finalist set. Llama was fastest and had the strongest investigation result: 3/3 objective contracts, all 6/6 evidence criteria, all native statistical results and all mechanical comparator results. Its warm factual median was 1.44 s and the 3B Q4 model used 2.02 GB on disk.
- These small, task-specific sets do not establish global model superiority. Stage A also showed all seven candidates at 12/12 factual end-to-end with varying raw exactness; its corrected investigation objective contract was 2/3 for each candidate, with evidence criteria 6/6 for all.

## Shared case limitations

The frozen B06 expected a clarification for “What was the CPI rate for Water in Gujarat (Rural) in September 2026?” The saved application traces show the deterministic semantic layer treating “CPI rate” as an explicit published year-over-year measure, accepting that scope and returning the official 0.00 percent value. All three candidates therefore received the same expected-disposition miss. This is a benchmark expectation conflict with the application’s current phrase semantics, not evidence that the model invented a number. The case remains in the frozen denominator.

The B07 supported comparison received a clarification from all three runs because the application could not resolve Maharashtra against the CPI catalogue, although each model proposed the state and Rural population. This is a shared application semantic-resolution limitation; it did not produce a numerical answer.

## Selection for fresh acceptance

Use `llama3.2:3b` at digest `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72` for Stage D. It was the fastest finalist and the only one to meet every Stage B investigation evidence and mechanical comparison criterion, while tying the others on final factual correctness. This is an evaluation selection only; it does not change Axiom’s production default. Stage D remains the independent acceptance gate.
