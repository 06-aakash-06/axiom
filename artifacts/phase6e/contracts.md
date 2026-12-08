# Investigation contracts

Use `src.axiom.investigation_contracts.InvestigationRequest` from Python or the JSON shape in [development-v3.json](development-v3.json). The target is a Phase 6C `Request(dataset, code, geography, period, unit, frequency, population)`. `baseline` is a distinct, earlier native period. Optional fields include a mapped concept ID, a proposed mechanism, publication `VintagePolicy`, assumptions, and unresolved constraints. The engine displays the last two as user input and gives them no evidence authority.

| Objective | Request value |
| --- | --- |
| Explain a statistical movement | `explain_movement` |
| Investigate a potential economic mechanism | `investigate_mechanism` |
| Compare qualified series | `compare_qualified_series` |
| Investigate apparent divergence | `investigate_divergence` |
| Identify evidence requirements | `identify_evidence_requirements` |

Evidence purpose can be `native_statistical_evidence`, `qualified_context`, or `evidence_requirements`. The latter two differ in permission. Only `qualified_context` can use eligible contextual candidates for computations. The native target and exact-scope comparator remain direct evidence. The first launch surface for natural language binds an explicit CPI category, measure, geography, population, and ordered ISO period pair. Unresolved input returns clarification. A completed proposal still requires human confirmation in the same session before the engine runs.

## Tools

| Action | Contract and permission |
| --- | --- |
| Resolve | Automatic `FrozenDatasets.series` and optional graph subject association. `CatalogueGraph.resolve` exposes IDs and exact catalogue labels. This stage establishes identity, independently of observations. |
| `discover` | Phase 6D `GraphQuery` over the exact target and pair of periods, using deployment-owned edges. Returns movement and comparator candidate IDs, permitted use, hypothesis obligations and reasons for rejection. |
| `observe cN` | Retrieve and replay the native observations for the candidate's window. Independent operand calls are scheduled with the discovery dependency and deduplicated by typed request. |
| `compare cN` | `FrozenDatasets.compare` and `verify_comparison`. Relative change for levels, percentage-point change for published annual rates. |
| `annual cN` | `AnnualChangeRequest` and annual replay. Monthly native series only. Level series require both lag operands and vintage qualification. |
| `decompose cN` | `ComparatorRequest` and independently replayed numerator-first diagnostic over four positive, edition-compatible CPI indices. |
| `relate tN tM` | Phase 6D `observed_relationship` replay on two verified native movements over the same window, frequency and calculation family. Retains the scope of both sides. |
| `verify tN` | Replay an already verified result. Direct calculations rebind the relevant source observations and check the calculation. Relationship replay checks the two operand calculations against their verified observations. |
| `gaps` | Snapshot the rejected candidates, missing complementary sources, hypothesis requirements and failures accumulated to that round. |

The model selects a required first action and may add bounded parallel selections. The action and argument grammar is independently checked. Complementary eligibility comes from candidate permission and investigation purpose. Failed, out-of-scope, unavailable, and previously executed actions cannot create verified findings. Handles such as `c4` and `t12` have meaning only inside their own run. The full Phase 6D contracts remain available to trusted local callers. [Phase 6D tool reference](../phase6d/tools.md)

## Result

`findings` contains headline, mathematical, contextual and observed relationship records. Each record carries a verified result ID and its exact observation IDs. `sources` carries observation values, native scope, publication status and provenance. The public development exports use SHA-256 observation IDs and omit local locators. Local runs retain the full locators. `hypotheses`, `gaps`, and `limitations` preserve the scope, mechanism boundaries and absent evidence. `model_finding_ids` and `retained_verified_result_ids` distinguish the model's choices from deterministic retention.

Each trace record carries a call ID, action, dependency IDs, relative monotonic timestamps, a success verdict, and source or calculation verification outcome. Model rounds record the response, parsed action, tokens, timing, and failures. End-to-end latency includes qualification, model inference, retrieval, calculations and rendering. No speedup can be inferred from overlapping reads alone.
