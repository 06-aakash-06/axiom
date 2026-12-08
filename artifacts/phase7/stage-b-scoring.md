# Stage B finalist validation scoring

Frozen before any finalist receives a Stage B case. Each finalist receives all 12 new factual turns and all three new typed investigations once under the common local Ollama provider interface.

## Factual

- Score proposal JSON and typed intent validity separately from the final application result.
- Compare the final accepted scope, measure, period roles, publication edition, operation/direction, output unit and exact value with the independent frozen SQLite/release ground truth.
- Compare operand identifiers and verified-claim flags with frozen evidence for supported answers.
- Record unsupported/ambiguous safe dispositions, unsupported numerical outputs, coverage, accuracy among answers, wrong-scope/measure/direction/unit and reconciliation corrections separately.
- A proposal's natural-language month name may be reported in a supplementary normalized-date diagnostic. The primary strict proposal score still requires every field to match, including null fields.

## Typed investigations

- Score exact target, expected status, expected satisfied obligations, expected missing obligations and each frozen evidence criterion.
- The satisfied obligation set is the expected obligation list minus the explicitly expected missing list. Missing obligations must match exactly.
- For native movement, accept either valid typed `difference` or `annual_rate_change` when the target, exact published-rate delta and percentage-point unit match the independent value.
- Compare all exact mechanical comparator effects independently. Report unsupported causal claims, verified findings, failed/invalid tool calls, rejected model rounds, re-planning rounds, tool/model calls and wall time.
- Keep partial findings and safe abstentions distinct from full completion. Expected incomplete mechanism results pass only when the frozen incomplete status and missing obligations match.

## Execution

- No retries. Save every attempted prompt, schema, output, provider/tool trace and failure as it happens.
- One candidate resident at a time; explicit local tag, loopback-only Ollama, temperature 0, seed 719, 180-token generation cap, 4096 context and 180-second request timeout.
- No hosted API, account change, paid fallback or external payload. Record cold first-call latency, warm request latencies, tokens, Ollama residency and host-memory snapshots separately.
- Stage B is finalist validation only. It cannot establish fresh acceptance or global model superiority.
