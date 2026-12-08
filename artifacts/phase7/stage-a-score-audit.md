# Stage A scoring and runtime audit

## Preserved attempt 1

The first run stopped after Qwen3's 12 saved factual cases because the investigation scorer treated source-row dictionaries as objects. The traceback, partial factual JSONL and known lower bound are documented in [stage-a-attempt-1-failure.md](stage-a-attempt-1-failure.md). The partial attempt is excluded from every comparison.

## Corrected full inference pass

All seven frozen candidates completed the same 12 factual turns and three typed investigations once in [stage-a-runs-v2](stage-a-runs-v2/). The run log records order and case outcomes. Each candidate file begins with its exact model digest and runner digest; the runner checked the frozen benchmark hashes before execution, and investigation records include the manifest hash. Provider events retain their prompt/schema, raw response, local call timing and token counts. The runner digest recorded in the case files is `75e5d2602bad1fec57d7592972dff12d34949c995cfd30f9a4ea6c15c571d259`.

The original embedded investigation scores contained two scoring-code errors. The raw JSONL files and the first summary are retained unchanged as [stage-a-results-v1-scoring-bug.md](stage-a-results-v1-scoring-bug.md) and [stage-a-summary-v1-scoring-bug.json](stage-a-summary-v1-scoring-bug.json). No live calls, expected outputs, input questions or acceptance criteria changed during correction.

1. **Equivalent typed operations:** the native movement action can return either an `annual_rate_change` or an exact published-rate `difference`. The first scorer accepted only the former. The corrected rerating accepts either operation only if its target, `percentage_point` unit and exact frozen value match.
2. **Expected missing obligations:** the first scorer compared satisfied obligations against the entire required-obligation list, including obligations explicitly expected to remain missing for the insufficient-mechanism case. The corrected check compares satisfied obligations to `expected obligations - expected missing`, then requires the missing set to match exactly.

[stage-a-corrected-ratings.json](stage-a-corrected-ratings.json) rerates the saved result traces against the unchanged frozen benchmark and expected values. It distinguishes expected partial outcomes from unexpected gaps. The corrected per-model table is [stage-a-results.md](stage-a-results.md).

## Findings that remain failures

- Every candidate answered 12/12 factual cases end to end, with zero wrong-scope, wrong-operation/direction, wrong-unit or unsupported numerical answers in this small screen. Each also returned schema-valid raw proposals for all 12 turns.
- Raw exact-full proposal scores were 2/12 for Qwen2.5 and 0/12 for the other six. The separate date-normalized diagnostic recognizes month-name dates as equivalent to `YYYY-MM`; it is descriptive and does not change the frozen strict score. Irrelevant non-null proposal fields still count as errors.
- Every candidate met all six evidence-presence criteria. The exact objective contract passed 2/3 cases per candidate after rerating. I01 and the intentionally insufficient I02 disposition matched. All candidates failed the frozen I03 complete-status/obligation expectation: the app reported `partial_findings` and an unresolved scope constraint after satisfying `scoped_discovery` and `evidence_requirements`. Phi-4-mini returned `bounded_abstention`. These are retained as failures, not relabelled as passes.
- Exact native movement values were correct for all three cases for six models; Phi-4-mini had no native result on I03. Mechanical comparator values were correct on two or three cases depending on the candidate. No unsupported causal claims were observed.

## Resource instrumentation limits

The runner captured per-case `vm_stat` and `memory_pressure -Q` snapshots. Its first implementation attempted `POST /api/ps`, which Ollama rejected with HTTP 405, so the saved traces do not contain API residency data. Manual checks during the run observed each loaded candidate on the Ollama process list at 100% GPU, with system-wide free-memory readings between 20% and 55%; after unload the free-memory reading was 73%. The exact per-model `size_vram` series is therefore unavailable for Stage A. The API method is corrected to GET before finalist and acceptance runs; those runs will capture exact residency after every case.
