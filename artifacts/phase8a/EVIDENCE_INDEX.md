# Axiom evidence index

This index maps the current technical claims to implementation, regression tests, preserved experiments, supporting commits and evidence status. Status describes the strength and scope of the evidence, not project readiness as a whole.

## Claim-to-evidence map

| Claim | Implementation reference | Relevant test | Experiment / preserved artefact | Supporting commit | Evidence status |
|---|---|---|---|---|---|
| Current factual route proposes typed CPI intent, cross-checks original wording, retrieves and validates before rendering | src/axiom/factual.py: Intent, reconcile, verify_semantics, execute_plan call, validate_answer; src/axiom/factual_semantics.py: observe, bind_statistics, bind_periods | tests/test_factual_phase6b.py, tests/test_factual_phase6b1.py, tests/test_factual_phase7a.py | artifacts/phase6b_holdout/handover.md; artifacts/phase7a/EXECUTIVE_HANDOVER.md | 6235666; ca67ecc; 1d7ea08 | Implemented; bounded language coverage and shared catalogue/lexicon assumptions |
| Original unsupported scope text can block retrieval before a number is returned | src/axiom/factual_semantics.py: scope_coverage; src/axiom/factual.py: reconcile, verify_semantics | tests/test_factual_phase7a.py:test_unknown_modifiers_block_retrieval_and_verification | artifacts/phase7/stage-d-runs/llama3.2_3b.jsonl X06; artifacts/phase7a/replay-qwen.jsonl | 1d7ea08 | Targeted correction verified; parser/guard share semantic vocabulary |
| Exact current CPI observation replay checks source, operands, rule and units | src/axiom/data.py: Plan, inputs; src/axiom/runtime.py: execute_plan; src/axiom/verifier.py: verify_record, independently_calculate | tests/test_snapshot.py; tests/test_axiom_phase3.py:test_tampering_uses_independent_source_and_arithmetic; tests/test_axiom_phase4.py | artifacts/phase4/holdout-*; artifacts/phase6f/factual-cli.log | 28d133a; 9980752 | Implemented and regression-tested; not universal intent validation |
| Local fact default remains Qwen 2.5 7B Q4, schema-constrained and loopback | src/discovery/model.py: Ollama; src/axiom/factual.py: run; src/axiom/investigation_agent.py: investigate | Mock-provider tests in factual and investigation suites | artifacts/phase7a/EXECUTIVE_HANDOVER.md; artifacts/phase7a/budget.jsonl | c07e56a; 5c7cc34 | Configuration confirmed; full factual acceptance outstanding |
| Four native dataset adapters preserve source and measurement scope | src/axiom/datasets.py: CATALOGUE, FrozenDatasets, Observation, retrieve, verify | tests/test_datasets_phase6c.py; tests/test_investigation_phase6e.py | artifacts/phase6c/README.md; artifacts/phase6e/coverage.md | 7a8fd4d | Implemented for listed frozen coverage; not all catalogue possibilities have observations |
| Current CPI snapshot coverage is 1,513,688 rows, 668 categories, 37 geographies and 68,804 observed scopes | src/axiom/data.py; local SQLite view cpi; artifacts/phase6e/coverage.md | tests/test_snapshot.py:test_completeness_and_unique_candidate_key | artifacts/phase6e/coverage.json; README current snapshot notes | 08d1777 | Snapshot-specific count; local database is not in Git |
| WPI, DES and PPAC adapters bind native code, scope, units and source locators | src/axiom/datasets.py: wpi, kerala, ppac, fuel, series | tests/test_datasets_phase6c.py | artifacts/phase6c/README.md; artifacts/phase6c/independent-checks.json; artifacts/phase6e/coverage.md | 7a8fd4d | Implemented; WPI vintage and DES weights/edition remain unknown |
| Candidate contextual evidence is checked against native measure, scope, periods and vintage | src/axiom/dataset_qualification.py: qualify, assess_vintage; src/axiom/investigation_tools.py: allowed, gaps | tests/test_datasets_phase6c.py:test_qualification_has_explainable_statuses; tests/test_semantic_phase6d.py | artifacts/phase6d/evaluation.md | 7a8fd4d; fe6191a | Implemented and bounded by encoded policies |
| Semantic graph separates official structure, curated mappings, observations and hypotheses | src/axiom/semantic_ontology.py: Ontology, seed_ontology; src/axiom/graph.py: SemanticGraph.query, CatalogueGraph | tests/test_semantic_phase6d.py:test_market_grades_and_non_substitution; test_extension_review_and_rejection | artifacts/phase6d/architecture.md; artifacts/phase6d/mapping-review.json | fe6191a; 7f0dedc | Implemented; mappings remain curated and fixed |
| Agent chooses only offered typed actions; orchestration owns qualification, dependencies, result binding and completeness | src/axiom/investigation_agent.py: offer, proposal, investigate; src/axiom/investigation_tools.py: actions, execute; src/axiom/investigation_verification.py | tests/test_investigation_phase6e.py; tests/test_investigation_phase6f.py | artifacts/phase6e/evaluation.md; artifacts/phase6f/evaluation.md | 03f07d0; 9980752 | Implemented bounded loop; model does not own scope or evidence authority |
| Investigation results and claims are run-scoped, source-replayed and tied to objectives | src/axiom/investigation_tools.py: _record, _execute, _reverify; src/axiom/investigation_verification.py: verify_result, assess_completeness | tests/test_investigation_phase6f.py:test_fabricated_and_cross_run_handles_fail_even_for_same_scope; test_native_headline_only_is_partial_for_annual_explanation | artifacts/phase6f/check_traces.py; artifacts/phase6f/trace-checks.log | 9980752 | Implemented and tested; objective contracts remain finite |
| Rule discovery is symbolic research; human-reviewed registry governs activation and rollback | src/discovery/search.py; src/discovery/expressions.py; src/axiom/scope.py: learn; src/axiom/registry.py: stage, decide, resolve, historical | tests/test_discovery_phase2.py; tests/test_axiom_phase3.py | docs/phase2/04_experimental_results.md; docs/phase3/06_evaluation_and_limitations.md | 28d133a | Experimental discovery plus operational human governance; no novel economic-law claim |
| CPI weighted aggregation and annual-rate checks include precision and closure limits | src/axiom/verifier.py: group_contribution, independently_calculate; src/axiom/scope.py | tests/test_discovery_phase2.py:test_weighted_aggregation_enforces_partition; tests/test_snapshot.py:test_weight_and_rounding_reconciliation | artifacts/phase2/results.json; artifacts/phase3/weight_stress.json | 28d133a | Verified for frozen cases; formula is documented and sample-bound |
| Phase 2 recovered known formulas and Phase 3 counterexample policy tied an informed static policy | src/discovery/search.py; src/axiom/scope.py: learn, score, candidates | tests/test_discovery_phase2.py; tests/test_axiom_phase3.py | docs/phase2/04_experimental_results.md; docs/phase3/06_evaluation_and_limitations.md | 08d1777 | Historical deterministic experiment; not novel formula discovery |
| Model factual capability is not independently accepted at full threshold | Current factual path and model configuration above | tests/test_factual_phase7a.py cover targeted regressions only | artifacts/phase7/stage-d-results.md; artifacts/phase7a/EXECUTIVE_HANDOVER.md; artifacts/phase7a/confirmation-results.jsonl | c07e56a; 5c7cc34 | Outstanding: 14/39 Llama fresh, 20/39 Qwen matched, 17/17 targeted live, 3/4 fresh scope |
| Local inference has zero API billing in historical runs, but local resource costs remain | src/discovery/model.py: Ollama returns billed_usd 0.0 | Not a correctness test | artifacts/phase7/zero_cost_execution.md; artifacts/phase7/stage-d-results.md | c07e56a | Historical local-only cost record; no hosted run, hardware/energy unpriced |
| Causal explanation is not established by current evidence | src/axiom/semantic_evidence.py; src/axiom/investigation_agent.py: assess_hypotheses; src/axiom/investigation_verification.py | tests/test_investigation_phase6f.py:test_mechanism_remains_unresolved_despite_native_movement; tests/test_axiom_phase3.py:test_causal_traversal_carries_gaps | artifacts/phase6f/evaluation.md; artifacts/phase6e/evaluation.md | 9980752; 03f07d0 | Explicit limitation; causal estimation is unimplemented |
| Phase 8A references describe current code and preserve old evidence | README.md and artifacts/phase8a/* | Link, diagram and source-preservation checks in FREEZE_RECEIPT.md | Source baseline 5c7cc34 and previous phase records | Phase 8A publication commit recorded in handover | Documentation-only current-state entrypoint |

## Historical-document accuracy notes

- Before Phase 8A, README.md pointed reviewers to the Phase 6F handover and repeated the old independent score of 13/17 as the current gate. It did not link the Phase 7A correction or the newer model evidence. The README front matter has been replaced with Phase 8A as the current source of truth.
- README.md previously treated the Phase 4 walkthrough/evaluation as the current integration entry point. Those documents remain useful historical records but are no longer the current review handover.
- Phase 6F, Phase 7 and Phase 7A reports remain unedited. Their dated conclusions are retained as historical evidence; the Phase 8A handover supersedes their “current” descriptions.
- The research and source capture files under research/phase6a/samples are local or excluded where indicated. The original confidential assignment PDF is not linked, copied or included.

## Evidence-status vocabulary

- **Implemented:** source code exists in the operational or callable local application.
- **Regression-tested:** preserved deterministic or scripted tests exercise the specific behavior.
- **Targeted:** a limited trace or test addresses an exposed failure; it does not establish broad acceptance.
- **Historical/descriptive:** a saved experiment records what happened under its exact design.
- **Experimental:** research code or results have not been promoted to operational authority.
- **Outstanding:** the stated evidence gate has not been passed.
- **Proposed:** no current implementation or acceptance evidence.

## Key commits referenced

| Commit | Relevance |
|---|---|
| 28d133a | Axiom baseline and early deterministic rule/runtime foundation |
| 08d1777 | Preserved Phases 1–6A discovery and evaluation records |
| 7a8fd4d | Typed frozen dataset retrieval and qualification |
| fe6191a | Catalogue-driven scoped semantic graph |
| 03f07d0 | Evidence-preserving bounded investigation tools |
| 9980752 | Investigation claim verification and objective completeness |
| 53c357e | Phase 6F evaluation and review runbook |
| c07e56a | Phase 7 model evaluation record |
| 1d7ea08 | Phase 7A explicit-scope correction |
| 5c7cc34 | Phase 7A reliability evidence; starting revision for Phase 8A |
