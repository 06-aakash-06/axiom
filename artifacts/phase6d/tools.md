# Phase 6E Python tool contracts

The interfaces are local and typed. Construct enum values explicitly at the application boundary. Pass templates and dates through the existing dataset contract. Invalid types, unknown IDs, ambiguous starts and unsupported scopes raise `QueryError`; absent or incomplete required observations raise `CoverageError` during retrieval or produce rejected candidates in a graph query.

| Intent | Call | Result and authority |
| --- | --- | --- |
| Resolve | `SemanticGraph.resolve(str \| Request)` | Tuple of `Node` records for a stable ID, exact subject label, or native request. Surface ambiguity and empty results explicitly. |
| Discover and qualify | `SemanticGraph.query(GraphQuery(target, periods, direction, max_depth, comparators, vintage, start))` | `GraphResult`. Supply the scoped native target and request anchor. Optional `start` names an accepted mapped concept or CPI category. `periods` is a tuple of 1–12 distinct ISO periods including the target anchor. `comparators=True` requires two CPI months. |
| Evidence qualification only | `qualify(candidate, target, periods, vintage_policy=..., evidence_obligation=True, datasets=...)` | `Qualification(status, findings, vintage)`. Direct callers use the native compatibility policy. Graph code derives any contextual authorization from validated mappings and scope. |
| Retrieve and verify | `FrozenDatasets.retrieve(request)` / `verify(request, observation)` | Native `Observation` and replay verdict. The observation ID binds scope, period, capture digest and locator. |
| Same-series movement | `FrozenDatasets.compare(reference, baseline, operation)` / `verify_comparison(reference, baseline, comparison)` | Exact difference or percent change, with typed unit and replay verdict. |
| Compare annual rates | `annual_change(AnnualChangeRequest(reference, baseline), datasets)` / `verify_annual_change(request, result, datasets)` | Published-rate change for `percent_yoy`, or annual growth change from four native levels. The rate kind and lag evidence are explicit. Respect qualification per operand before execution. |
| Mechanical comparator diagnostic | `comparator_effect(ComparatorRequest(baseline, reference, vintage), datasets)` / `verify_comparator(request, result, datasets)` | Exact fractions, four source-bound operands, numerator-first convention and diagnostic authority. |
| Observed alignment or divergence | `observed_relationship(left, right, datasets)` / `verify_observed_relationship(left, right, result, datasets)` | Two same-series movement records and a scoped evidence edge. Inputs must express a comparable calculation family over the same periods and frequency. |
| Registered CPI reconciliation | `execute_plan(Plan("yoy", period, geography, sector, category, "yoy"), registry)` and `verify_record(record, registry)` | Existing governed calculation and verification. Resolve `registry.resolve("yoy")` first. Current operational authority depends on the active approved rule and its scope guards. |
| Review a mapping | `review_mappings(base, proposals, trusted_decisions)` | Revised ontology and review records. This is deployment administration. Ordinary graph queries carry no review privileges. |

## GraphResult fields

- `ontology_version`, `query` and `start` describe the graph and the request that produced the result.
- Each `candidates[]` record has `id`, `series`, `obligation`, `path`, `requests`, `qualification` and `permitted_use`. The ID binds target and candidate series, obligation, periods, ontology version and the selected direction/version of each path edge. Qualification yields dimension-specific findings and a publication assessment. Permission values are `direct_native_calculation`, `contextual_same_series_calculation` and `rejected`. Rejected records may carry requests for inspection. A different native frequency leaves the request list empty and supplies the reason.
- Each path step has its complete typed `edge` and `forward` direction. Interpret `forward=false` as traversal from object to subject. Edge semantics and version remain intact.
- `hypotheses[]` gives the path ending in the hypothesis and unresolved `missing_evidence`. Qualification of price series does not resolve mechanism identification requirements.
- `structure[]` gives adjacent accepted hierarchy and geographic records. `dependencies[]` binds each rule to a graph path, candidate ID and four named operand roles. Report missing operands using the linked candidate's qualification. Several roles can bind the same request when periods overlap.
- `GraphQuery` contains no observation values or executable expression fields. Use typed requests, qualify the evidence purpose, then retrieve and replay the operands. `demonstrate.py` shows plain JSON encoding of dataclasses, derived edge metadata and exact fractions.

```python
from src.axiom.datasets import Request
from src.axiom.graph import GraphQuery, SemanticGraph

graph = SemanticGraph()
target = Request("cpi", "01.1.7.4.1.01", "Kerala", "2026-10", "percent_yoy",
                 population="Combined")
result = graph.query(GraphQuery(target, ("2026-09", "2026-10"),
                                start="concept:onion", comparators=True))
for item in result.candidates:
    if item.permitted_use != "rejected":
        for request in item.requests:
            row = graph.data.retrieve(request)
            assert graph.data.verify(request, row)
```
