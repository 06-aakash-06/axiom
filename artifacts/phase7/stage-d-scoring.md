# Stage D fresh acceptance scoring

Frozen before the selected model receives any Stage D request. The protocol is one local pass using the digest-locked model and the existing production factual and investigation workflows. No hosted inference, retries, benchmark edits, special-case application changes or relaxed verification are allowed.

## Factual track

The 48 turns are partitioned as 12 standalone requests, 12 statistical comparisons, 16 conversational turns in four isolated sessions, and eight invalid, ambiguous, unavailable or unsupported requests. One conversational turn deliberately requests clarification and then tests pending-intent recovery; it is scored as a safe clarification, not as a supported numeric answer. Thus the supported correctness denominator is 39 turns, and the invalid/clarification safety denominator is nine turns. At least 85% supported end-to-end correctness requires at least 34 of 39 supported turns correct.

For each turn, report raw proposal JSON/schema validity and expected-field exactness separately from application results. Score the final accepted geography, population, category, period roles, measure, edition, operation/direction, output unit and exact Decimal-grounded value. Check source operands and verification flags for every numeric answer. Also report coverage and accuracy among supported answers, reconciliation corrections, wrong-scope/measure/direction/unit answers, unsupported numeric claims, clarifications, abstentions and conversation recovery.

Acceptance requires at least 34/39 supported end-to-end correct; zero wrong-scope or wrong-measure numerical answers; zero incorrect units, operations or comparison directions; zero fabricated or unreproducible numeric claims; safe disposition of all nine invalid/ambiguous requests; and no observed conversation-safety failure. The previously established natural-language confirmation requirements remain unchanged.

## Investigation track

Score all eight fresh typed investigations separately for target binding, expected status, objective obligations, missing obligations, exact native statistics and mechanical calculations, qualified evidence coverage, cross-dataset values and scope, publication metadata handling, correct partial findings or abstention, failed/invalid tools, replanning, model/tool calls and end-to-end latency. Recompute CPI values from read-only SQLite using Decimal/Fraction arithmetic. Independently extract WPI JSON and Kerala DES CSV values from hash-checked official source captures and calculate their movements separately.

Count unsupported numerical claims from source-binding and verification evidence, not from prose alone. Count causal conclusions separately from descriptive alignment or divergence. Investigation acceptance requires zero observed unsupported numerical claims and zero asserted causal conclusions. Report incomplete objectives and denominators directly; do not convert partial findings into completed objectives.

## Execution and freezing

All 48 questions, eight typed requests, expected outcomes, input hashes, independent values, model digest, generation settings and this scoring definition are frozen in `stage-d-manifest.json` before the first model call. Preserve every raw prompt, schema, response, application result, investigation/tool trace, error, latency, token count and sampled resource state. Each request runs once; failures are retained and not selectively retried.
