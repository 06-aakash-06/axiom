# Phase 9C.3 — Contracts, Authority, and Handoff

## Implemented recovery changes

- Explorer and Adjudicator structured outputs now use action-specific `anyOf` branches with action-required fields. Proposal records use run-scoped `T#`, `E#`, `B#`, and `N#` handles instead of long native IDs and evidence digests.
- A deterministic proposal compiler expands handles into existing claim, evidence, and provenance contracts. It creates relation-specific obligation names from versioned policy; model support is retained as `model_asserted`, while omitted or uncited support stays `missing`. It does not manufacture evidence or upgrade a model judgment to satisfied evidence.
- Parser and compiler endpoint checks reject evidence handles as relationship endpoints; denotation must be a source term to an explicit draft concept, and influence hypotheses must link explicit concepts. The exact error from the second live trial is covered by a fixture.
- The run coordinator reserves up to two calls for adjudication and one requested counterexample/reconsideration. Optional `stop_after_first_claim` bounds recovery packets.
- `RunResult.claims`, `NativeSemanticGraph.claims(run_id=...)`, and `candidates(run_id=...)` are scoped to the originating run. Candidate records include `claim_id`, `run_id`, `projection_id`, exact left/right native bindings and captures, relation, six qualification dimensions, alternatives, evidence gaps, and claim status.
- Candidate export skips same-series self-pairs and excludes rejected or dependency-stale claims. Qualification remains independent across semantic identity, raw-level comparability, temporal overlap, profile eligibility, mechanism plausibility, and causal evidence. The 24 paired-change/same-geography monthly profile is only the default demonstration profile; registered profiles include cross-geography monthly changes and index-to-price growth.
- Publication validation checks originating run/projection, same-capture evidence, and whether cited evidence was actually exposed in that run's tool events. Recomputed digests check internal stored-record consistency only; the validator explicitly does not claim to prove semantic sufficiency. Adjudication is not publication. A trusted local human decision is still required to publish authoritative knowledge.

## Native graph and downstream API

The graph extends existing Axiom ontology node/edge contracts and supports typed graph traversal with `NativeGraphQuery(target_id, projection_id, max_depth, limit, include_drafts, relation_types)` through `NativeSemanticGraph.query_native`. Programmatic access also includes:

- `graph.source_term(term_id)` for a projected native descriptor.
- `graph.bindings(term_id, limit, offset)` for lazy exact native series binding and continuation.
- `graph.binding(dataset, series_id, capture_id)` for exact series/capture resolution.
- `graph.claims(run_id=...)`, `graph.claim(claim_id)`, and `graph.evidence(claim_id)` for claim status and evidence obligations.
- `graph.candidates(run_id=...)` for typed Phase 9D `RelationshipCandidate` records. These may remain draft or unresolved exploratory hypotheses; they do not grant trusted authority.

The candidate fixture verifies distinct source-series binding, capture identity, qualification separation, run/projection provenance, evidence gaps, and exclusion of rejected/stale claims. **No live claim or candidate was produced in Phase 9C.3**, so the live handoff path has not passed an end-to-end semantic acceptance check.

Binding and pair enumeration remains deliberately bounded (`max_bindings=6`, at most 24 pairs per claim). Because no live claim reached export, this recovery did not establish whether those bounds omit an eligible coconut scope. Revisit only when a supported claim exercises the generic handoff; do not treat fixture enumeration as live coverage.

## Refresh and authority limits

New native terms are handled by a new projection. New observations with unchanged publisher descriptors do not stale semantic identity claims; analysis qualification is recalculated from the selected capture/profile. Changed or removed terms, missing evidence, and unavailable captures append an unresolved dependency status for affected claims; unrelated claims and historical graph versions remain intact. Conflicting same-ID Phase 9B descriptor metadata remains rejected. Arbitrary in-place source metadata rewrites remain unsupported and must use the explicit unresolved refresh path.

Drafts and unresolved hypotheses may be queried and exported with their status and evidence gaps. Rejected and stale claims cannot become trusted graph edges or eligible candidates. No causal assertion is authorized by a semantic relation or descriptive profile.

## Coverage and readiness

| Coverage measure | Actual result |
| --- | ---: |
| Projected native source terms | 2,161 |
| Publisher hierarchy edges | 1,801 |
| Pinned source captures | 6 |
| Live model-selected metadata inspections | 2 |
| Live usable claims / adjudications / candidates | 0 / 0 / 0 |
| Independent human annotations or acceptances | 0 |

The structural counts describe the projection, not semantic discovery coverage. Live semantic acceptance, criticism, candidate qualification, and downstream descriptive verification are all **unresolved**. The Phase 9D readiness gate is **not met**. Stop at this boundary.

The raw live tool traces contain metadata returned from the pinned official-source projection, but no separate independent source oracle or human semantic annotation was used in this recovery. These traces demonstrate what the model saw; they do not independently validate the proposed interpretation.

## Verification

- Focused suite: `.venv-phase9c2/bin/python -m unittest tests.test_semantic_induction` — **7 tests, OK**.
- Syntax and runner check: `.venv-phase9c2/bin/python -m py_compile src/axiom/semantic_agent.py src/axiom/semantic_tools.py src/axiom/semantic_graph.py src/axiom/semantic_governance.py src/axiom/semantic_store.py scripts/phase9c3/run_trial.py` and `.venv-phase9c2/bin/python scripts/phase9c3/run_trial.py --help` — **passed**.
- Full offline suite: `.venv-phase9c2/bin/python -m unittest discover -s tests -v` — **116 tests in 62.833 seconds, `OK`**.

Live traces are preserved separately in `recovery_trial_1.jsonl` and `recovery_trial_2.jsonl`; they contain no claim IDs because neither trial created a claim. There are no live review dispositions or live-generated candidates to report.
