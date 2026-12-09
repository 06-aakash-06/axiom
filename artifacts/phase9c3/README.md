# Phase 9C.3 — Targeted Semantic Recovery

**Status: recovery and safety work complete; live semantic quality gate not met.**

Work was performed on `codex/phase9c2-semantic`, descending from Phase 9C.2 handover `cf354998db31cb6a3c2d6a5e68fe3e29f001604d`. The run stayed on the pinned v2 projection and the provisionally selected local Qwen model. No database rebuild, hosted inference, model download, or Phase 9D implementation was performed.

| Measure | Result |
| --- | ---: |
| Frozen local trials | 2 |
| New model calls / 12-call ceiling | 4 / 12 |
| Model-selected metadata inspections | 2 |
| Usable claims | 0 |
| Adjudicator calls | 0 |
| Live relationship candidates | 0 |
| Phase 9D readiness | **Not met** |

The first trial exposed incomplete proposal generation under the prior long-ID contract. The second used action-specific schemas, short handles, a compact proposal compiler, a larger output budget, and a reserved adjudication budget. Qwen then returned a complete-shaped proposal but confused an evidence handle with the semantic object and supplied an unsupported general definition. A focused endpoint type guard was added and covered by fixtures after that trial; it has not been verified in another live call. The bounded recovery stop rule was honored, so a second economic family was not attempted.

## Evidence and reproduction

- [RECOVERY.md](RECOVERY.md) records the frozen configuration, raw decisions, failure analysis, and escalation recommendation.
- [AUTHORITY_AND_HANDOFF.md](AUTHORITY_AND_HANDOFF.md) records the implemented contracts, authority boundaries, candidate API, coverage, and Phase 9D gate.
- [INITIAL_TRIAL.json](INITIAL_TRIAL.json) and [RECOVERY_TRIAL_2.json](RECOVERY_TRIAL_2.json) preserve each frozen trial setup and code digests.
- [recovery_trial_1.jsonl](recovery_trial_1.jsonl) and [recovery_trial_2.jsonl](recovery_trial_2.jsonl) preserve complete model/tool events and outcomes.
- The non-overwriting runner is [run_trial.py](../../scripts/phase9c3/run_trial.py). Its reproduction command is `.venv-phase9c2/bin/python scripts/phase9c3/run_trial.py --tranche artifacts/phase9c3/INITIAL_TRIAL.json`; it intentionally refuses to rerun an existing output or a changed projection/model. The test commands are `.venv-phase9c2/bin/python -m unittest tests.test_semantic_induction` and `.venv-phase9c2/bin/python -m unittest discover -s tests -v`. Do not use the runner to exceed this phase's inference allowance.

Targeted semantic tests passed: **7 tests, OK**. The final offline regression passed: **116 tests in 62.833 seconds, `OK`**, using `.venv-phase9c2/bin/python -m unittest discover -s tests -v`. Syntax compilation and the runner help check passed. No independent human semantic annotation or acceptance occurred. Fixture success demonstrates contract behavior only, not live semantic quality.

## Handover

The code keeps model proposals exploratory, preserves human publication as a separate action, binds candidate exports to their originating claim/run/projection, and fails closed on wrong endpoint types. The live evidence does not establish that the local model can construct a usable claim. Do not start Phase 9D from this result. The smallest next experiment is one approved hosted semantic-model trial against the same frozen packet and projection, using the repaired typed contract and a six-call ceiling; it was not run and requires approval before any paid inference.
