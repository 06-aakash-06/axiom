# Phase 9C.2 implementation blueprint

Use `/Users/aakash/Documents/Intern-2` with canonical remote `https://github.com/06-aakash-06/axiom.git`. Verify the checkout, fetched main and the accepted Phase 9C.1 design revision. If the specified repository or approved design is unavailable, stop and report the missing prerequisite. Work on a separate implementation branch from the verified main baseline and bring in the approved design if needed. Preserve uncommitted user work. Respect `AGENTS.md` for milestone commits, pre-push review and public content. The design below becomes an implementation assignment only after approval.

## Build sequence

| Checkpoint | Files to create or extend | Work and exit evidence |
| --- | --- | --- |
| 1. Pin contracts and fixtures | New `src/axiom/semantic_contracts.py`, `tests/test_semantic_induction.py`. | Define schema-v1 records and exact error enums. Isolated fixtures cover two same-named centres, CPI Current/Back, WPI code-only parent, PPAC daily/derived, crop-year and missing metadata. Add planner-independent authority assertions. Start independent annotation in parallel with implementation. |
| 2. Project official structure and bind identity | Add `src/axiom/semantic_projection.py`; extend `economic_catalogue.py` with a native-ID lookup and read-only metadata enumeration. | Build publisher-specific term skeletons over existing adapters and a lazy scoped binding cache. Reuse CPI's category table and WPI's pinned taxonomy, retain DES literal labels and agricultural code namespaces. Compare official IDs, select deterministic sample bindings and record gaps. Verify no Layer A writes and no full CPI offset crawl. |
| 3. Extend the graph in place | Extend `semantic_ontology.py`, `graph.py`, and `semantic_review.py` with native-compatible records, query profile and review entry points. | Legacy default and tests remain unchanged. Native query returns source facts, scoped reviewed statements and typed gaps; explicit draft view handles competing proposals. Verify hierarchy cycles and invalid endpoint rejection, bridge ambiguity and scope substitution blocks. Add inverse indexes only where traversal needs them. |
| 4. Add audit store and bounded tools | New `src/axiom/semantic_store.py`, `semantic_tools.py`. | Implement event writes, immutable evidence references, review CAS, candidate channels, deterministically scoped handles and two-sided scope qualification. Exercise digest stability, concurrent promotion, resume and stale dependency fixtures. Store isolated local semantic data under an ignored path. |
| 5. Run the agents | New `src/axiom/semantic_agent.py`; optional per-instance settings in `src/discovery/model.py`. | Implement one coordinator and explorer/adjudicator schema builders. Prove dynamic tool choice, revision, targeted counterexample, safe exit, verified provenance and no authority escalation through a scripted provider. Then trial installed models live as specified in evaluation. Preserve factual and investigation default provider settings. |
| 6. Expose demo and receipts | New `src/axiom/semantic_cli.py`; add scoped read-only view in `local_ui.py`; optional fixed-profile calculation in `semantic_evidence.py`. | CLI runs and reviews the same state the UI renders. Use a compact graph and evidence details. Create one capture-pinned deterministic descriptive result and independent verification fixture. For each demo run record versions, real model calls, action history, counts, statuses and result. |
| 7. Evaluate and hand over | Tests under `tests/`, restrained evidence handover under `artifacts/phase9c2/`. | Run the necessary offline regression suite once final, execute the frozen live protocol within budget, preserve misses and report each gate. Rehearse with exact source captures. Public handover includes only permitted summaries, schemas, receipt hashes and commands. |

## Executable contracts to implement

Use the existing Python stack, `sqlite3`, `dataclasses`, `ProposalProvider`, frozen source readers and typed error patterns. Prefer the current lockfile dependencies. Use strict schema validators with fixtures for the model-tool shapes. No new server dependency is required.

```python
# Proposed API signatures and config, illustrative
project(catalogue, manifest, *, version, store) -> ProjectionReceipt
resolve_native(catalogue, ref: NativeBindingRef) -> EconomicSeries
bridge_legacy(request: Request, *, capture_id, purpose) -> BridgeResult
run_semantics(spec: RunSpec, *, catalogue, store, provider) -> RunResult
review_claim(claim_digest, *, decision, reviewer, expected_version, reason) -> GraphVersion
query_native(query: NativeGraphQuery, *, version, view="reviewed") -> NativeGraphResult
qualify_relationship(left, right, *, scope, profile) -> RelationshipQualification
export_candidates(query_result, *, profile=None) -> tuple[RelationshipCandidate, ...]
```

Use `NativeBindingRef(dataset, series_id, capture_id)` and `ObservationRef(binding, period, publication_edition, observation_id)`. An exact binding is invalid for a dataset or capture where it cannot be resolved, even if its hash exists elsewhere. `NativeGraphQuery` carries a typed term/concept/native-binding target, version, scope, direction, requested relation classes and caps. `NativeGraphResult` carries visited nodes, scoped edge or claim references, exact bindings, per-path privileges, gaps and continuation. Keep analytical permissions separate for each resulting operand. `RelationshipQualification` exposes the six axes from the system design, underlying Phase 9B assessment, overlap notes and any supported fixed profile. `BridgeResult` includes explicit `verified | unresolved | incompatible`, provenance and reason. Eliminate implicit default capture from every Phase 9C.2 analytical read. Do not pass a raw model-generated selector to retrieval.

### Storage and migration

| Data | Minimum persisted key and invariant |
| --- | --- |
| `projection`, `term`, `binding` | `projection.digest`, `(projection_id,term_id)`, `(projection_id,series_id,capture_id)`. Binding joins term + capture + canonical descriptor fingerprint and source key. Keep optional lazy selector cache separate from canonical projection digest. |
| `run`, `run_event` | Run ID pins manifest, policy/schema versions, configuration and budget. Event key `(run_id, sequence)`, unique logical action idempotency key, canonical payload digest, outcome, attempt and receipt. Persist the attempted call before dispatch and persist validated result before feeding it back. |
| `evidence`, `claim`, `claim_dependency` | Hash normalized evidence tuple and claim payload. Foreign-key claims to evidence/support/contradiction/gap links with typed obligations. Index dependencies by dataset, capture, term, descriptor field digest and coverage window as applicable. |
| `decision`, `graph_version`, `projection_edge` | Append-only reviewer event keyed by claim digest and event sequence. Graph version has parent, manifest/schema/policy, ordered active digest and creation event. Materialized edge keys include typed predicate and scope digest. Transaction revalidates referenced version and flips singleton active pointer only on success. |

Version storage with `PRAGMA user_version` and a transaction. The initial migration creates only the separate semantic DB and imports legacy seeds as a provenance-tagged projection. Preserve the legacy rule ledger, reviewed mapping format, evidence JSON, legacy IDs and SQLite files. Old callers tolerate the semantic store being absent. New read views can explicitly choose prior graph versions. A failed update leaves the active pointer and old claims intact. On an unsupported schema version, report a structured error and keep data readable through the matching prior checkout. Fixture rollback checks include interruption before publication and a stale writer losing CAS. Same-ID conflicting capture metadata arrives as an upstream ingestion error under Phase 9B; keep the old capture, record the affected refresh as unresolved, and leave capture-scoped source descriptor migration for a follow-up.

### Runtime execution and entry points

Use proposed module entry points below. Derive CLI, UI and test fixtures from the same contracts.

```text
.venv313/bin/python -m src.axiom.semantic_cli run --manifest <pinned-json> --mode survey
.venv313/bin/python -m src.axiom.semantic_cli run --manifest <pinned-json> --seed <label-or-term-id>
.venv313/bin/python -m src.axiom.semantic_cli show --run <run-id> --include-drafts
.venv313/bin/python -m src.axiom.semantic_cli review <claim-digest> --approve --expect-version <version> --reason <reason>
```

Use a trusted local CLI review authority, explicitly attributed to the operator; provide no writable review endpoint in the simplified UI. In a run, persist a pinned projection receipt first. Return partial data for missing registered captures under explicit run status, and keep those datasets in the coverage denominator. Advance frontier → explorer → validate and run typed tools → draft → adjudicate → report. Budget counters apply to retries and per-run history. Review enters separately and may approve a narrow relation even when analytical or mechanism obligations remain missing, provided the relation-specific publication obligations pass. Evidence-gathering attempts and counterexamples form a trace. Avoid preloading Phase 9A findings or hardcoding demo labels in scheduling.

## Scope and scheduling

| Time box | Required output and fallback |
| --- | --- |
| Day 1 | Verify sources, create fixtures and exact bridge, project native term skeletons, add deterministic graph view. If capture metadata is incomplete, expose structural gaps and continue on the available pinned sources. |
| Day 2 | Wire strict tools, deterministic coordinator, proposal and adjudication calls, ledger and trusted review. If a model struggles with JSON, shrink evidence packets and use its opt-in token budget before changing the schema. Preserve raw failures. |
| Day 3 | Run the local model screen, validate the compact demo, add/descriptively verify one graph-selected calculation if its operands qualify, integrate the read view. Static receipts may aid debugging and remain labeled replay. |
| Day 4 | Rehearse two live families, run independent evaluation within resource budget, review acceptance and deliver handover. If independent annotation or model performance is late, ship the witnessed demo with explicit pending/failed acceptance and exact exit gaps. |

Target the December 14 delivery with local source access, a working runtime and parallel independent review. If time is tight, prioritise the shared graph, live action/adjudication trace, exact evidence and a simple HTML graph render. A bounded CLI plus static receipt viewer is the fallback when UI wiring slips. A general analytics runner, natural-language investigations over the new catalogue, automated human approval and full corpus traversal are future work. Production inference authority is unchanged in this delivery.

Before each milestone commit, run the fixture subset for that milestone. At final checkpoint run the repository offline suite using the existing Phase 9B instructions and report exact test counts. Add fixture tests for source-bounded tool handles, deduplication/canonical graph projection, review trust, statistical grain, mechanism semantics, delta invalidation and case coverage. Record separate live run denominators and budgets. Check that the six-source inventory is available or honestly incomplete, the flagship and unseen-family pipelines run end to end, all emitted public relations bind valid evidence, a safe numerical result is independently replayable, and inherited factual/investigation workflows retain their authority. Judge empirical acceptance separately using [the frozen protocol](EVALUATION.md). Report implementation and handover SHAs and push status. Stop at the Phase 9D boundary once the deliverable and its open acceptance gaps are recorded.
