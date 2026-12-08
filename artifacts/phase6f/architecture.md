# Integrated verification architecture

The investigation follows one typed request through catalogue discovery, evidence qualification, source replay, calculation, claim rendering and objective assessment. The API accepts trusted typed requests. The natural-language CLI and UI stage a narrow CPI proposal and require explicit confirmation. The confirmation token binds the request to the session and scope revision. Confirming a new scope runs a fresh investigation with fresh evidence. Prior results are session history.

| Layer | Responsibilities |
| --- | --- |
| A · Source and verification | Frozen adapters identify native series and publication metadata and read the corresponding local captures. The scheduler verifies retrieval bindings and checks that the returned series, period and coverage match the tool request. The factual workflow continues to use its separate semantic binding and raw-source statistical verifier. |
| B · Catalogue and governance | The catalogue supplies category identities and hierarchy. The ontology and reviewed mappings define graph traversal and evidence permissions. Qualification retains native subject, geography, population, frequency, units, aggregation and vintage. Proposed edges specify missing evidence. The existing rule registry handles reviewed rules and historical replay. The numerator-first comparator is an explicitly unregistered diagnostic. |
| C · Planning and reporting | Qwen proposes bounded tool batches, observes results, and selects result handles or abstains. Deterministic code owns tool authorization, retrieval dependencies, operations, exact arithmetic, rendered claims, hypotheses and completeness. The live trace records model proposals and deterministic retention separately. |

## Verification boundaries

1. The explicit CPI grammar binds verb, category, native measure, geography, population and ordered dates to a typed proposal. Confirmation uses the stored request and rejects stale or foreign tokens. The trusted typed entry point validates the native catalogue identity before inference.
2. The verifier binds the discovery query to the same target, periods, concept start, graph depth, comparator setting and vintage policy.
3. A publishable candidate must match the graph obligation, permitted purpose and native series identity. Contextual results require a path and retain their distinct native construct. Index comparators use the target CPI series at index-point measure.
4. Each calculation consumes retrieval calls from the same run. The scheduler checks coverage, exact series, period and source replay. The report verifier checks the retrieval dependencies and publication policy for every operand, including annual lags.
5. The verifier reconstructs the selected operation and ordered roles. It checks difference versus percent change, published versus derived annual rates, and exact comparator values. A descriptive relationship must bind to two verified same-window movements.
6. The report accepts run-scoped verified IDs. Deterministic rendering attaches each exact value and unit to the result and observation IDs. A report can carry raw observations as evidence without treating them as a verified movement. Free-form numerical or causal claims are outside the proposal schema.
7. The objective policy checks the verified findings and unresolved obligations before assigning a conclusion. An explicit model finish cannot make an incomplete report complete.

Investigation source replay shares the frozen adapters and parsing. The result verifier adds a separate scope and operand-role check and some arithmetic is shared with production. The existing closed-form comparator check and the public trace audit provide additional arithmetic checks. Neither establishes an independent implementation of all source parsing or a new factual acceptance result.

## Hypotheses

The directional rule for crude WPI and pump prices is declared by native dataset and subject. It tests one contemporaneous implication of an existing proposed edge. Alignment and divergence are descriptive. Chennai pump prices carry city scope. Kerala DES onion prices retain their grades. Neither city nor grade-specific evidence adds population or geographic authority. A mechanism assessment keeps channel-specific exposure, timing and controls visible. Mechanical CPI effects retain their convention and use derived rates separately from published YoY statistics.

[Implementation](../../src/axiom/investigation_verification.py) · [Phase 6E architecture](../phase6e/architecture.md) · [Coverage](../phase6e/coverage.md)
