# Phase 9D graph and candidate contract

This is the implemented programmatic boundary for downstream investigation. It consumes versioned semantic claims and exact captured series; it does not infer a statistical result or promote a semantic claim.

## Typed records

```python
@dataclass(frozen=True)
class NativeBinding:
    dataset: str
    series_id: str
    capture_id: str
    selector: dict
    descriptor_digest: str

@dataclass(frozen=True)
class RelationshipCandidate:
    id: str
    claim_id: str
    relation: str
    left: NativeBinding
    right: NativeBinding
    qualification: dict
    alternatives: tuple[str, ...]
    evidence_gaps: tuple[str, ...]
    status: str
```

`NativeBinding` is not a model-generated selector. `NativeSemanticGraph.bindings(term_id, limit≤12, offset)` enumerates exact catalogue descriptors for one pinned source term. `NativeSemanticGraph.binding(dataset, series_id, capture_id)` re-resolves the stored selector and rejects a changed native ID, capture or descriptor digest.

`qualification` has six independent axes:

1. `semantic_identity`: reviewed mapping, unresolved proposal or hypothesis authority.
2. `raw_level_comparability`: existing Phase 9B descriptor assessment, including differences and unknown metadata.
3. `temporal_overlap`: native common periods, calendar compatibility and exact geography relationship.
4. `descriptive_eligibility`: one result per registered profile, with transformation, contiguous period count, gaps, positivity and publication-vintage status.
5. `mechanism_plausibility`: hypothesis status, evidence gaps and explicit lack of causal authority.
6. `causal_evidence`: not established in Phase 9C.2.

The default profile `same_geography_monthly_changes_v1` is a bounded demonstration profile (24 contiguous paired changes). Additional registered profiles currently include `cross_geography_monthly_changes_v1` and `index_price_monthly_changes_v1`. A candidate can be useful to Phase 9D even when direct raw-level comparison is refused; the selected profile and transformation must remain visible.

## Graph query and retrieval

`NativeGraphQuery` accepts a target term/concept/native node, optional projection, depth `0..8`, node limit `1..500`, draft inclusion and relation filters. The result identifies the graph version and returns nodes, edges, truncation and a continuation node hint. The hint starts a new bounded traversal from that node; it is not an exact resumable page cursor, so callers should deduplicate nodes and edges across traversals.

The consumer can inspect exact source history, claim obligations and evidence references through the same graph instance:

```python
from src.axiom.semantic_graph import NativeSemanticGraph, NativeGraphQuery

graph = NativeSemanticGraph(projection_id="projection:<pinned-id>")
page, next_offset = graph.bindings(term_id, limit=12)
binding, series = graph.binding(dataset, series_id, capture_id)
observations = graph.history(binding)  # exact capture, at most 400 observations
claim = graph.claim(claim_id)           # relation, scope, status, obligations, alternatives
evidence = graph.evidence(claim_id)     # immutable evidence handles and payloads
slice_ = graph.query_native(NativeGraphQuery(term_id, max_depth=2, limit=50))
```

`graph.candidates(statuses=..., max_bindings=6)` exports candidates only from existing claims. It emits exact left/right bindings, the six-axis qualification, alternatives, evidence gaps and claim status. Per claim, candidate pair expansion is capped at 24; binding pages are capped at 50 by the graph and at 12 by the agent tools. It does not enumerate all possible relationships or run the Phase 9D statistic.

The CLI exposes the same contracts:

```sh
python -m src.axiom.semantic_cli graph TERM_ID --projection PROJECTION_ID --depth 2 --limit 50
python -m src.axiom.semantic_cli bindings TERM_ID --projection PROJECTION_ID --limit 12
python -m src.axiom.semantic_cli claim CLAIM_ID
python -m src.axiom.semantic_cli candidates --projection PROJECTION_ID --status unresolved
```

## Verification and present limitation

The targeted candidate-export fixture binds two real source series through the existing catalogue, checks their exact capture IDs, verifies all six qualification fields and confirms that missing obligations remain visible. It exercises generic native history qualification without using a hardcoded relationship in runtime code.

Neither live model run emitted a well-formed claim, so this phase has **zero model-generated relationship candidates** and no candidate-selected association or independent arithmetic replay. The fixture proves the API contract only. Phase 9D should begin its investigation work only after a bounded live run demonstrates a valid evidence-backed claim or an explicit, source-grounded abstention.
