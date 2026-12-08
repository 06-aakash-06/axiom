# Stage A screening results

Corrected full pass only; the aborted first attempt is separately preserved and excluded. End-to-end sample: 12 factual turns plus three typed investigations per candidate. Investigation scores use the saved-trace rerating in [stage-a-corrected-ratings.json](stage-a-corrected-ratings.json); frozen expectations did not change.

| Model | Fact E2E | Raw schema | Raw exact full | Raw date-normalized full | Objective contract | Native arithmetic | Comparator | Evidence criteria | Calls | Tokens in/out | Factual p50 (s) | Candidate time (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `gemma4:e2b-it-q4_K_M` | 12/12 | 12/12 | 0/12 | 2/12 | 2/3 | 3/3 | 2/3 | 6/6 | 27 | 16237/1155 | 1.679 | 55.909 |
| `llama3.1:8b` | 12/12 | 12/12 | 0/12 | 1/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 16335/1461 | 2.891 | 93.804 |
| `llama3.2:3b` | 12/12 | 12/12 | 0/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 17115/1352 | 1.474 | 45.355 |
| `ministral-3:8b-instruct-2512-q4_K_M` | 12/12 | 12/12 | 0/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 32911/1212 | 2.365 | 108.092 |
| `phi4-mini:3.8b-q4_K_M` | 12/12 | 12/12 | 0/12 | 1/12 | 2/3 | 2/3 | 2/3 | 6/6 | 26 | 14835/1231 | 1.641 | 47.398 |
| `qwen2.5:7b-instruct-q4_K_M` | 12/12 | 12/12 | 2/12 | 3/12 | 2/3 | 3/3 | 2/3 | 6/6 | 27 | 16552/1269 | 2.471 | 77.981 |
| `qwen3:8b-q4_K_M` | 12/12 | 12/12 | 0/12 | 0/12 | 2/3 | 3/3 | 3/3 | 6/6 | 27 | 16971/1591 | 3.255 | 106.289 |

Raw exact-full requires every proposal field to match the frozen expected value after case/whitespace normalization; a separate diagnostic normalizes month-name dates to YYYY-MM. Both still require every field (including nulls) to match. The objective contract score requires exact target, expected status, expected satisfied and missing obligations, all evidence criteria, and no unsupported causal claims. Native movement accepts either valid typed difference operation when its exact published-rate change and unit match the frozen ground truth.

The end-to-end factual metric is the primary correctness score after Axiom reconciliation and evidence verification. See [stage-a-score-audit.md](stage-a-score-audit.md) for the implementation defects corrected during saved-trace rerating.
