# Phase 6D semantic graph architecture

```mermaid
flowchart LR
  Q["Phase 6E caller<br/>typed target, periods, evidence purpose"] --> G["SemanticGraph<br/>resolve, traverse, explain"]
  O["Versioned ontology<br/>concepts, hierarchy, scoped mappings,<br/>proposed mechanisms, rules"] --> G
  R["Deployment-owned review records<br/>proposal digest, decision, reason"] --> O
  G --> K["Phase 6C qualification<br/>native scope, periods, publication policy"]
  K --> D["FrozenDatasets<br/>CPI, WPI, PPAC, Kerala DES"]
  D --> S["Local frozen sources<br/>and observation identifiers"]
  K --> T["Direct, contextual, rejected<br/>typed requests and evidence gaps"]
  T --> V["Verified observations and calculations<br/>scoped divergence and diagnostic effects"]
  D --> V
  A["Existing rule registry<br/>approval and version lineage"] --> V
```

The graph projects 74 typed series from four datasets and 16 official CPI categories from the existing frozen catalogue. The other nodes identify economic concepts, commodity families, grades, geography, sampling or population, markets, measures, publishers, rules and source bindings. The 491 base edges connect 131 nodes. [Machine-readable graph](ontology.json)

The phase extends `src.axiom.graph` alongside the existing evidence traversal and rule lineage projection. The official CPI parent edges come from the same SQLite catalogue. The annual rule uses the Phase 2 ontology identity and points to the existing registry operation. The Phase 6C retrieval and source verifiers retain authority over observation identities, values, scope and provenance. Series nodes carry `Request` templates. Their dates serve as valid native placeholders, while identity excludes the requested observation date. The graph fetches only evidence periods named by a query. It does not load the observation table into memory. [Phase 6C handover](../phase6c/README.md)

## Relationship semantics

| Semantics | Relations | Query use |
| --- | --- | --- |
| Structural | `component_of`, `is_a`, `located_in`, `available_from`, `market_stage`, `has_measure`, `has_coverage` | Discover child components and compatible commodity routes. Inspect official parents, containment and native statistical metadata. |
| Measurement | `measured_by`, `contextual_evidence_for` | Discover native candidates through accepted mappings. Qualification determines usable evidence. |
| Mechanism hypothesis | `potentially_influences` | Explore proposed pathways with directional scope, preconditions and unresolved evidence requirements. |
| Statistical dependency | `depends_on` | Identify the rule and exact request for each index operand. Runtime rule approval remains registry-governed. |
| Evidence | `supported_by`, `observed_comparison` | Link source binding metadata or two verified native calculations for a specific window. |

Edges have stable directional IDs, relationship class, version, governance status, provenance, rationale, scope, preconditions, limitations and evidence requirements. Empty scope dimensions leave that dimension unconstrained by the edge. Native series still carry their own dimensions. Observation comparison edges are created on demand and never seed traversal. The observed edge is an ordered comparison record, with no causal direction implied. [Observed edge records](observed-relationships.json)

For a native target, traversal starts with its accepted measurement binding. CPI navigation follows children for discovery and exposes adjacent parents separately for inspection. Commodity links lead to scoped native measurements and separate grade nodes. Series are terminal evidence candidates. Upstream traversal follows incoming hypothesis edges and preserves their original subject and object. Downstream follows outgoing hypothesis edges. `Direction.NONE` disables exploration of hypotheses. The breadth-first search takes a deterministic first shortest path, limits it to eight hops, and deduplicates nodes and reported hypotheses. Publisher, geography, source, and observed edges are excluded from discovery traversal, preventing accidental crossovers through common metadata. Geographical containment is consulted explicitly as a qualification rule for city evidence.

## Mapping and qualification policy

- Direct use requires exact native statistical identity. Comparator operands use the exact target CPI category, geography, population and index series. Another CPI component, a separate commodity grade, WPI, PPAC or DES can supply a context-specific native calculation when qualified.
- Kerala's CPI `state_or_ut` and DES `state` share `geo:state_or_ut:kerala`. DES's market coverage and weights remain unknown. Chennai maps under Tamil Nadu via containment and retains city scope. National WPI can provide national context. Kerala DES is rejected for All India and Tamil Nadu targets. No hierarchy walk or hypothesis can authorize substitution.
- Qualification evaluates an obligation's exact native measure, periods and frequency. For September and October 2026 CPI YoY, September and October 2025 index values are a separate comparator obligation. Published 2025 rates remain missing. Frequency mismatches are rejected unless another explicitly supported native request addresses the obligation. PPAC monthly means require every calendar day.
- Publication outcomes distinguish compatible recorded metadata, unknown accepted by policy, unavailable edition or status, incompatible requirements, and unverified required metadata. A known-compatible outcome means the recorded metadata satisfies the stated policy for each operand. It provides no broader proof of cross-source publication comparability.
- Mapping review replays proposed, reviewed, accepted and rejected records by digest. The purpose of the reviewer attribution is auditability. Authorization resides in the Git-reviewed deployment configuration handed to `review_mappings`. The tool caller cannot provide `trusted_decisions` in `GraphQuery`. Acceptance requires independent reviewer attribution, an explicit note, a valid transition and passing native endpoint, construct and scope checks. The demonstration accepts daily Chennai petrol and rejects mapping that series to diesel. It uses simulated review records that never alter the base graph or rule ledger. [Extension evidence](mapping-review.json)

## Statistical dependencies

A rate based on CPI indices is `100 × (I(t) / I(t−12) − 1)`. The separately measured published rate remains authoritative for a request to reproduce the release. Axiom's rule registry resolves approval for executions of the annual reconciliation operation.

For the new diagnostic, let `x, y` be the baseline month's current and prior-year indices, and `u, v` the reference month's equivalents. The numerator-first convention computes `100 × (u−x)/y` from the numerator movement at the old denominator, then `100 × u × (1/v−1/y)` from replacing the denominator while holding the new numerator. The second term absorbs the interaction. The exact fractions sum to the change in the index-derived annual rates. The code checks the same native scope, complete positive operands and a single captured edition basis. Verification rebinds every operand and uses a closed-form expression. Published changes, derived changes and their differences are available separately in the evidence. These mechanical terms provide no economic attribution. The comparator is an unregistered diagnostic with a proposed graph edge.
