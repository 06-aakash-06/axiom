# Phase 9C.4 — Semantic Recovery

**Verdict: NOT READY for Phase 9D.** The live pipeline now performs model-selected catalogue exploration, constrained pair assessment, adaptive counterexample retrieval, claim compilation, and Adjudicator review. It did not produce a live relationship candidate that passed review and qualification.

The final local recovery used 11 of the 18 permitted inference calls across four preserved trials. It produced one live claim, which the Adjudicator rejected; one separate model abstention; and zero live candidates. The offline suite passed once with 120 tests, no failures, no errors, and no skips. No hosted inference or model download was used.

## Evidence package

- [RECOVERY.md](RECOVERY.md) — diagnosed failures, model configurations, trial ledger, exact dispositions, and coverage counts.
- [HANDOFF.md](HANDOFF.md) — implementation contracts, graph/binding integration, candidate API, limitations, and reproduction commands.
- [FULL_OFFLINE_REGRESSION.log](FULL_OFFLINE_REGRESSION.log) — complete final unittest output.
- `INITIAL_QWEN3_TRIAL.json` and `qwen3_trial_1.jsonl` — original corrected-prompt Qwen3 trial.
- `QWEN3_PAIRWISE_TRIAL_2_FREEZE0_SUPERSEDED.json` — pre-inference freeze rejected by preflight because it included hierarchy-reference handles; zero inference calls.
- `QWEN3_PAIRWISE_TRIAL_2_FREEZE1.json` and `qwen3_pairwise_trial_2.jsonl` — first pairwise recovery; geography search returned no results and the model repeated the request.
- `QWEN3_PAIRWISE_TRIAL_3.json` and `qwen3_pairwise_trial_3.jsonl` — corrected geography retrieval; live claim and rejection.
- `QWEN25_PAIRWISE_TRIAL_4.json` and `qwen25_pairwise_trial_4.jsonl` — matched Qwen2.5 comparison; grounded abstention.

Each JSONL file preserves the exact local request prompt, structured-output schema, provider settings, raw response, runtime timing/token counters, typed tool results, run-scoped claims, and candidate export result. Superseded and failed evidence is retained.

## Implementation summary

The optional pairwise path gives the model a short first decision (choose two returned source terms or finish), retrieves exact metadata for that pair, and gives it a compact proposal/abstention/counterexample decision. The coordinator binds endpoints to the selected pair, limits evidence handles to the pair’s returned evidence, constructs required relation-specific obligations, and retains model support as unverified. A single counterexample round trip is allowed; a second request is excluded by schema and parser. The existing standard strategy and provider defaults remain unchanged.

The recovery also corrected generic geography-counterexample ranking and JSON deserialization of claim alternatives during graph rebuild. Regression tests cover the new contracts and graph path. These engineering fixes do not establish model semantic accuracy.

The source projection remains `projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1`: 2,161 native source terms, 1,801 publisher hierarchy edges, and six pinned captures. These are structural counts, not semantic discovery coverage.

The project branch is `codex/phase9c2-semantic`; main was not changed. Commit SHAs and push status are recorded in the final handover message after publication.
