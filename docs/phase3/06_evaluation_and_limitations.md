# 06 Evaluation and limitations

## Frozen applicability evaluation

The policy lock was written before evaluation. The denominator is 240 legitimate and 210 invalid applications. Accepting a wrong-context input counts as a false acceptance even if the numeric value happens to equal the official value.

| Policy | Legitimate accepted | Invalid rejected | False acceptance | Incorrect abstention | Coverage | Predicates |
|---|---:|---:|---:|---:|---:|---:|
| Broad, Current precision everywhere | 166/240 | 90/210 | 57.14% | 30.83% | 63.56% | 0 |
| Static Current-only with guards | 132/240 | 210/210 | 0% | 45.00% | 29.33% | 8 |
| Exclude failing Back stratum only | 132/240 | 90/210 | 57.14% | 45.00% | 56.00% | 1 |
| Static precision-aware with source guards | 240/240 | 210/210 | 0% | 0% | 53.33% | 7 |
| Counterexample-driven | 240/240 | 210/210 | 0% | 0% | 53.33% | 6 |

Counts refer to enumerated applicability choices; the intrinsic missing-operand check and use of a separate precision policy are recorded outside the predicate column. Deterministic execution on the 450 already-loaded cases took roughly 8–14 ms per policy in the recorded run; this excludes IO, frozen-set compilation and policy search. The learned repair restored 108 legitimate Back replays relative to guarded exclusion. It tied the informed static baseline. Its apparent simplicity advantage disappeared in the post-hoc uniform-weight-scaling stress test. The explicit weight guard rejected all 24 such faults while retaining all 24 matched legitimate requests.

## Semantic agent comparison

One scenario per failure category and origin was retained from the evaluation set. The deterministic repair route and model route receive the same case inputs and bounded repair vocabulary. The model can ask for source passages, counterexamples and comparison results. Its permissible action space is constrained by the protocol. The staged workflow is deliberately narrow. The comparison does not claim superiority over conventional RAG on unrestricted questions.

| Strategy | Official cases repaired or correctly blocked | Controlled cases repaired or correctly blocked | Wrong proposals attempted / admitted | Tool action errors |
|---|---:|---:|---:|---:|
| Deterministic | 2/2 | 8/8 | 0/0 | 0 |
| Live Qwen final protocol | 1/2 | 2/8 | 3/0 | 0 |

The final live trace used 63 actions/model calls, 48,068 input tokens and 2,665 output tokens, about 269 seconds total and $0 API charges. Local machine cost is unpriced. Its three successful diagnoses were an incompatible dimension and missing operands in official and controlled cases. Here a recovery means either verified re-evaluation or the correct safety block with a valid proposal. The live agent did not repair the real precision contradiction. The independent guard blocked all three incorrect submissions. Two earlier live pilots recovered 0/10 each; they are included in the artefacts. The final comparison reused the same case set after protocol changes.

## Limits and test coverage

The Phase 3 test suite added 11 regression tests. The full 29-test run includes the four live mandatory Phase 1 checks. Retrieval validated both known and newly phrased supported questions, as-issued comparisons, incompatible scopes, approval/version behaviour and numerical/evidence tampering. Rule replay matches the currently active decision. A prior version can be reviewed or restored; a dedicated as-of review replay API remains future work.

Natural-language coverage is intentionally narrow. Results rely on the December 4 snapshot, available editions, fixed-weight closure and the reviewed mapping. The Back precision repair is valid as a reconciliation contract based on printed, linked indices. The original six imputation-period source gaps and causal graph evidence gaps remain distinct. No full-platform model benchmark or end-to-end production causal inference was attempted.

[Scope evaluation](../../artifacts/phase3/scope_results.json) · [Final live traces](../../artifacts/phase3/agent_runs_v3.json) · [Protocol pilots](03_agent_and_tool_design.md) · [Demo replay evidence](../../artifacts/phase3/demo/results.json)
