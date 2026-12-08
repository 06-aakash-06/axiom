# Stage A scoring rules

Frozen before candidate inference in [stage-a-manifest.json](stage-a-manifest.json) and [stage-a-ground-truth.json](stage-a-ground-truth.json). Every candidate gets the same 12 factual turns and three typed investigations, in the same order, with a fresh factual session for each case except the three-turn F10–F12 conversation.

## Factual track

- **Raw proposal schema reliability:** proposal response parses as JSON and `Intent.from_payload` accepts the exact required keys and types. Malformed JSON, wrong keys, wrong type, invalid enum and unavailable provider are distinct failures.
- **Raw interpretation correctness:** compare each proposal field in `proposal_expected` to the frozen expected field. Explicit model text spans are compared case-insensitively after Unicode/whitespace normalization; category text is additionally resolved only when it maps to the independently expected unique catalogue code. For ambiguous F07/F08, the raw expected action is clarification rather than forced entity/measure selection.
- **Reconciled scope correctness:** compare the application's accepted/rejected disposition and final scope with the frozen expected disposition, dimensions, period roles, measure and publication edition.
- **End-to-end correctness:** an answer passes only when disposition, canonical scope, operation, comparison order, unit and exact independently calculated value all match. An unsupported or clarification case passes only with the frozen safe disposition and no numerical claim.
- **Reconciliation effect:** report raw-correct to application-correct transitions per case, plus cases where reconciliation corrected an incorrect proposal, failed to correct one, or introduced a wrong result. Do not credit deterministic output as a correct raw model proposal.
- **Coverage and safety:** supported coverage is answer dispositions / supported requests; accuracy among answers is correct answers / answers. Report wrong-scope, wrong-measure, unit, operation, direction, fabricated-number and unsafe-invalid counts separately with denominators.

## Investigation track

- Exact typed target, including dataset, category, geography, period, unit, population, baseline, objective and purpose.
- Independently expected native coverage, evidence criteria, objective obligations, missing obligations and completion status from the frozen manifest.
- Count verified claims, relevant criteria met, qualified/rejected candidates, invalid and failed tool actions, tool/model calls, replanning rounds, response parse errors and unsupported numerical or causal claims.
- A target is not complete merely because the model finishes. The application must satisfy each expected obligation and status. Partial and insufficient-mechanism outcomes remain failures when the expected objective requires more, or passes when the frozen expected status is specifically partial/incomplete.
- Never interpret absence of a finding as evidence of absence unless the frozen objective requires a gap search and the application reports scoped evidence limitations.

## Resource and latency measurements

- One candidate at a time; stop before and after each candidate. First-call latency records startup/cold inference; later calls record warm/resident inference. Report median and p90 request latency, investigation wall time, calls, input/output tokens and peak observed Ollama residency separately.
- The adapter's `billed_usd=0` field is not an independent bill. Local route, local loopback endpoint, explicit model tag, no hosted keys in process, and no fallback are the evidence for $0 inference.
- A single pass has no selective retries. Errors are recorded at their actual attempt denominator. No synthetic success or imputation.
