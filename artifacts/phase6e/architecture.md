# Phase 6E investigation architecture

![Phase 6E investigation flow](architecture.png)

[Vector diagram](architecture.svg) · [Editable Graphviz source](architecture.dot)

## Layer B

`CatalogueGraph` reads the official category IDs, labels and immediate parents from the frozen SQLite catalogue. Each investigation projects both native CPI measures for its validated target and direct children at the selected geography and population. The original Tamil Nadu transport query also reaches its established fuel and passenger-service bindings. Structural paths are visible for a category even where a series or period is absent. The projection uses no observation nodes and never constructs the category-by-geography-by-population product.

The existing traversal produces candidate paths, periods, rule operands, hypothesis obligations and qualification verdicts. A graph route conveys structural membership, measurement, or a hypothesis with explicit limits. A category parent may expose its CPI components. It cannot borrow a component's cross-dataset relationship. The established Tamil Nadu transport route retains its explicit hypotheses. Complementary price series keep their source geography, market stage, aggregation and statistical measure. Daily PPAC remains a separate frequency.

The planner receives the request objective, an explanation of each available action, qualified candidate handles, previous results and reasons for missing evidence. Qwen chooses complementary series, calculations, comparisons, and which verified results to highlight. It can select several tools in a round, observe the resulting evidence and failures, and choose a different action in the next round. The protocol reserves initial discovery, the target movement, an available CPI annual comparator diagnostic for movement and mechanism objectives, and a final reporting opportunity. Those obligations keep optional evidence retrieval from exhausting the budget before the target has been addressed. The decision trace preserves both Qwen's response and the parsed action.

## Layers C and A

Every candidate handle is scoped to one graph result and one investigation. The scheduler checks native type, candidate obligation, qualification, purpose, frequency and requested publication policy. Annual growth derived from levels qualifies the prior-year observations separately. The model has no operation that submits a native value, executable code, queries outside the scope, or mapping and rules decisions.

Each scheduled calculation needs verified observation dependencies. The coordinator deduplicates native requests and submits independent reads to a bounded thread pool. CPI connections open read-only per lookup and never cross threads. Each worker owns its dataset adapter and parsed cache. A successful read replays the native observation identity against its source binding. Phase 6D calculations then run over a restricted adapter containing only verified operands. Each calculation replays its own contract. The trace records dependencies and monotonic start and end times. Graph qualification makes its own bounded coverage reads before scheduled evidence retrieval.

Only successful result IDs can enter the report. Rendering obtains exact values, native measures, and observation and source references from trusted objects. Mathematical comparator effects use the Phase 6D numerator-first diagnostic. Differences between opposed or flat series describe their movements over the window. They do not supply identification. Crude and pump-price pairings can test a limited contemporaneous implication while leaving exposure, lags, pricing decisions and downstream effects unresolved.

## State and stop conditions

Each run has its own graph result, rejected candidates, verified observations, calculations, trace and hypothesis gaps. A session holds the active run, earlier results as history, and at most one pending correction or confirmation. A valid follow-up creates a new run and requalifies the revised scope. Failed overrides leave the prior result intact. Reset clears both active and historic state. The confirmation token is bound to the session instance and pending revision.

Application limits cap rounds, tools, worker count and calls per proposal. Equivalent requests are deduplicated. Two consecutive rounds without a successful tool stop unproductive execution. The result records budget exhaustion, model failure, abstention, or completion. If a budget expires after verification, the output can retain a bounded partial result, clearly separated from Qwen's own final selections.
